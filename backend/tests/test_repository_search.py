from __future__ import annotations

import asyncio
import unittest

from app.services.repository_search import RepositorySearchAdapter, _search_terms

FILES = {
    "README.md": ["Explore this codebase and upload a ZIP to begin."],
    "src/App.tsx": ["<button>Upload ZIP</button>"],
    "backend/app/main.py": [
        "@app.post('/repositories')",
        "async def upload_repository(file: UploadFile):",
        "    contents = await file.read()",
        "    archive = zipfile.ZipFile(BytesIO(contents))",
        "    raise HTTPException(400, 'Upload must be a valid ZIP file')",
    ],
    "backend/tests/test_api.py": [
        "response = self.upload(make_zip({'a.py': 'x'}))  # ZIP upload",
    ],
}


async def fake_search(repository_id: str, q: str, context_lines: int = 0) -> dict[str, object]:
    matches = []
    for path, lines in FILES.items():
        for number, line in enumerate(lines, start=1):
            if q.casefold() in line.casefold():
                match = {"path": path, "line_number": number, "line": line}
                if context_lines:
                    start = max(1, number - context_lines)
                    end = min(len(lines), number + context_lines)
                    match["context_start_line"] = start
                    match["context_end_line"] = end
                    match["context"] = "\n".join(lines[start - 1 : end])
                matches.append(match)
    return {"matches": matches}


class RepositorySearchAdapterTests(unittest.TestCase):
    def test_question_words_are_not_search_terms(self):
        self.assertEqual(
            _search_terms("Where is the ZIP upload handled in this codebase?"),
            ["upload", "ZIP"],
        )

    def test_all_terms_are_searched_and_code_ranks_first(self):
        snippets = asyncio.run(
            RepositorySearchAdapter(fake_search).search(
                "repo", "Where is the ZIP upload handled in this codebase?"
            )
        )
        self.assertTrue(snippets)
        # The backend handler lines must outrank the README/UI mentions.
        self.assertEqual(snippets[0].path, "backend/app/main.py")
        # Context must include the handler definition, not just error lines.
        self.assertIn("async def upload_repository", snippets[0].content)


if __name__ == "__main__":
    unittest.main()
