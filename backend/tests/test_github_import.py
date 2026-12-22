from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main


def make_zip(entries: dict[str, bytes | str]) -> bytes:
    payload = BytesIO()
    with ZipFile(payload, "w", ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return payload.getvalue()


class GitHubImportTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.previous_repositories_dir = main.REPOSITORIES_DIR
        main.REPOSITORIES_DIR = Path(self.temp_dir.name) / "repositories"
        self.addCleanup(
            setattr, main, "REPOSITORIES_DIR", self.previous_repositories_dir
        )
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_parse_github_url_variants(self):
        self.assertEqual(
            main._parse_github_url("https://github.com/owner/repo"),
            ("owner", "repo", None),
        )
        self.assertEqual(
            main._parse_github_url("https://github.com/owner/repo.git"),
            ("owner", "repo", None),
        )
        self.assertEqual(
            main._parse_github_url("https://github.com/owner/repo/tree/feature/x"),
            ("owner", "repo", "feature/x"),
        )
        self.assertEqual(
            main._parse_github_url("git@github.com:owner/repo.git"),
            ("owner", "repo", None),
        )
        for bad in (
            "https://example.com/owner/repo",
            "https://github.com/owner",
            "https://github.com/owner/repo/issues/1",
            "not a url",
        ):
            with self.subTest(url=bad), self.assertRaises(HTTPException):
                main._parse_github_url(bad)

    def test_github_import_strips_top_level_and_excludes_secrets(self):
        archive = make_zip(
            {
                "repo-main/src/main.py": "print('hello')\n",
                "repo-main/README.md": "hi\n",
                "repo-main/.env": "SECRET=1\n",
                "repo-main/node_modules/pkg/index.js": "x\n",
            }
        )
        with patch.object(main, "_download_github_zip", return_value=archive):
            response = self.client.post(
                "/repositories/github",
                json={"url": "https://github.com/owner/repo"},
            )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["source"], "github")
        self.assertEqual(body["file_count"], 2)
        listing = self.client.get(f"/repositories/{body['repository_id']}/files")
        self.assertEqual(
            [item["path"] for item in listing.json()["files"]],
            ["README.md", "src/main.py"],
        )

    def test_github_import_rejects_non_github_url_with_clear_message(self):
        response = self.client.post(
            "/repositories/github", json={"url": "https://example.com/a/b"}
        )
        self.assertEqual(response.status_code, 422)
        message = response.json()["error"]["message"]
        self.assertIn("github.com/owner/repository", message)

    def test_invalid_zip_error_explains_reason(self):
        response = self.client.post(
            "/repositories",
            files={"file": ("repo.zip", b"not a zip", "application/zip")},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("valid ZIP", response.json()["error"]["message"])

    def test_zip_upload_excludes_node_modules_and_env(self):
        response = self.client.post(
            "/repositories",
            files={
                "file": (
                    "repo.zip",
                    make_zip(
                        {
                            "src/main.py": "print(1)\n",
                            "node_modules/pkg/index.js": "x\n",
                            ".env": "SECRET=1\n",
                            ".env.example": "KEY=\n",
                        }
                    ),
                    "application/zip",
                )
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["file_count"], 2)


if __name__ == "__main__":
    unittest.main()
