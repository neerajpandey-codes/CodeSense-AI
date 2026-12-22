from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi.testclient import TestClient

from app import main


def make_zip(entries: dict[str, str]) -> bytes:
    payload = BytesIO()
    with ZipFile(payload, "w", ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return payload.getvalue()


class RepositoryMapTests(unittest.TestCase):
    def setUp(self) -> None:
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

    def upload(self, entries: dict[str, str]) -> str:
        response = self.client.post(
            "/repositories",
            files={
                "file": ("repository.zip", make_zip(entries), "application/zip")
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["repository_id"]

    def test_map_returns_files_languages_and_deterministic_structure(self) -> None:
        repository_id = self.upload(
            {
                "README.md": "# Example\n",
                "src/main.py": "print('hello')\n",
                "src/web/app.ts": "export {};\n",
            }
        )

        response = self.client.get(f"/repositories/{repository_id}/map")

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertTrue(payload["nodes"])
        self.assertTrue(payload["groups"])
        self.assertIn("edges", payload)
        self.assertEqual(
            {key: payload[key] for key in ("repository_id", "summary", "structure")},
            {
                "repository_id": repository_id,
                "summary": {
                    "total_files": 3,
                    "total_folders": 2,
                    "languages": [
                        {"name": "Markdown", "file_count": 1},
                        {"name": "Python", "file_count": 1},
                        {"name": "TypeScript", "file_count": 1},
                    ],
                },
                "structure": [
                    {
                        "path": "README.md",
                        "type": "file",
                        "language": "Markdown",
                    },
                    {
                        "path": "src",
                        "type": "directory",
                        "children": [
                            {
                                "path": "src/main.py",
                                "type": "file",
                                "language": "Python",
                            },
                            {
                                "path": "src/web",
                                "type": "directory",
                                "children": [
                                    {
                                        "path": "src/web/app.ts",
                                        "type": "file",
                                        "language": "TypeScript",
                                    }
                                ],
                            },
                        ],
                    },
                ],
            },
        )

    def test_map_includes_unknown_file_types(self) -> None:
        repository_id = self.upload({"assets/logo.custom": "asset"})

        response = self.client.get(f"/repositories/{repository_id}/map")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["summary"]["languages"],
            [{"name": "Unknown", "file_count": 1}],
        )
        self.assertEqual(response.json()["summary"]["total_folders"], 1)

    def test_map_for_empty_repository(self) -> None:
        repository_id = self.upload({})

        response = self.client.get(f"/repositories/{repository_id}/map")

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["nodes"], [])
        self.assertEqual(payload["edges"], [])
        self.assertEqual(payload["groups"], [])
        self.assertEqual(
            {key: payload[key] for key in ("repository_id", "summary", "structure")},
            {
                "repository_id": repository_id,
                "summary": {
                    "total_files": 0,
                    "total_folders": 0,
                    "languages": [],
                },
                "structure": [],
            },
        )

    def test_map_for_missing_repository_uses_existing_error_envelope(self) -> None:
        response = self.client.get("/repositories/not-a-repository/map")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json(),
            {
                "error": {
                    "code": "http_error",
                    "message": "Repository not found",
                }
            },
        )
