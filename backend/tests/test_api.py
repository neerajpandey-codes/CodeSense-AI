from __future__ import annotations

import stat
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from fastapi.testclient import TestClient

from app import main


def make_zip(entries: dict[str, bytes | str]) -> bytes:
    payload = BytesIO()
    with ZipFile(payload, "w", ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return payload.getvalue()


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.repositories_dir = Path(self.temp_dir.name) / "repositories"
        self.previous_repositories_dir = main.REPOSITORIES_DIR
        main.REPOSITORIES_DIR = self.repositories_dir
        self.addCleanup(
            setattr, main, "REPOSITORIES_DIR", self.previous_repositories_dir
        )
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def upload(self, payload: bytes):
        return self.client.post(
            "/repositories",
            files={"file": ("repository.zip", payload, "application/zip")},
        )

    def test_health_routes(self):
        expected = {"status": "ok", "service": "codesense-api"}
        self.assertEqual(self.client.get("/health").json(), expected)
        self.assertEqual(self.client.get("/api/health").json(), expected)

    def test_upload_list_and_search(self):
        source = "def greet():\n    print('hello')\n"
        readme = "Hello project"
        response = self.upload(make_zip({"src/main.py": source, "README.md": readme}))
        self.assertEqual(response.status_code, 201, response.text)
        uploaded = response.json()
        self.assertEqual(uploaded["filename"], "repository.zip")
        self.assertEqual(uploaded["file_count"], 2)
        self.assertEqual(
            uploaded["total_bytes"], len(source.encode()) + len(readme.encode())
        )

        repository_id = uploaded["repository_id"]
        listing = self.client.get(f"/repositories/{repository_id}/files")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(
            [item["path"] for item in listing.json()["files"]],
            ["README.md", "src/main.py"],
        )

        search = self.client.get(
            f"/repositories/{repository_id}/search", params={"q": "HELLO"}
        )
        self.assertEqual(search.status_code, 200)
        self.assertEqual(
            search.json()["matches"],
            [
                {"path": "README.md", "line_number": 1, "line": "Hello project"},
                {"path": "src/main.py", "line_number": 2, "line": "    print('hello')"},
            ],
        )
        self.assertFalse(search.json()["truncated"])

    def test_rejects_zip_path_traversal(self):
        for unsafe_path in (
            "../escape.txt",
            "/absolute.txt",
            "C:/drive.txt",
            "folder/../../escape.txt",
            "folder\\..\\escape.txt",
        ):
            with self.subTest(path=unsafe_path):
                response = self.upload(make_zip({unsafe_path: "nope"}))
                self.assertEqual(response.status_code, 400, response.text)
                self.assertFalse((Path(self.temp_dir.name) / "escape.txt").exists())

    def test_rejects_symlink_zip_entry(self):
        payload = BytesIO()
        with ZipFile(payload, "w") as archive:
            info = ZipInfo("link")
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "../../outside")
        response = self.upload(payload.getvalue())
        self.assertEqual(response.status_code, 400)

    def test_rejects_non_zip_and_unknown_repository(self):
        self.assertEqual(self.upload(b"not a zip").status_code, 400)
        self.assertEqual(
            self.client.get("/repositories/not-a-uuid/files").status_code, 404
        )

    def test_search_requires_a_query(self):
        upload = self.upload(make_zip({"a.txt": "text"}))
        repository_id = upload.json()["repository_id"]
        self.assertEqual(
            self.client.get(f"/repositories/{repository_id}/search").status_code, 422
        )


if __name__ == "__main__":
    unittest.main()
