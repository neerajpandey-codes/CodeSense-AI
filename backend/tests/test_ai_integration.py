from __future__ import annotations

import asyncio
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from app.schemas.snippet import CodeSnippet
from fastapi.testclient import TestClient

from app import main
from app.api.routes import MAX_SNIPPET_CHARS, _bounded_snippets, get_llm_service
from app.core.config import Settings
from app.services.llm_service import (
    LLMInvalidResponseError,
    LLMService,
    LLMTimeoutError,
    LLMUnavailableError,
)

SAMPLE_SOURCE = (
    "# authentication\n\ndef authenticate(token):\n    return token.split('.')[0]\n"
)


def make_zip(entries: dict[str, str]) -> bytes:
    payload = BytesIO()
    with ZipFile(payload, "w", ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return payload.getvalue()


class FakeLLM:
    async def generate_json(self, system_instruction, user_prompt, response_schema):
        if "answer" in response_schema["properties"]:
            return {
                "answer": "Authentication checks the token before returning a user.",
                "sources": [{"path": "src/auth.py", "start_line": 1, "end_line": 1}],
            }
        return {
            "summary": "A possible issue is present.",
            "findings": [
                {
                    "severity": "medium",
                    "title": "Token may be empty",
                    "description": "The token is not checked before it is split.",
                    "suggested_fix": "Validate the token before splitting it.",
                    "sources": [
                        {"path": "src/auth.py", "start_line": 1, "end_line": 1}
                    ],
                }
            ],
        }


class FailingLLM:
    def __init__(self, error):
        self.error = error

    async def generate_json(self, system_instruction, user_prompt, response_schema):
        raise self.error


class AIIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.previous_repositories_dir = main.REPOSITORIES_DIR
        main.REPOSITORIES_DIR = Path(self.temp_dir.name) / "repositories"
        self.addCleanup(
            setattr, main, "REPOSITORIES_DIR", self.previous_repositories_dir
        )
        main.app.dependency_overrides[get_llm_service] = lambda: FakeLLM()
        self.addCleanup(main.app.dependency_overrides.clear)
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def upload_repository(self, content: str = SAMPLE_SOURCE) -> str:
        response = self.client.post(
            "/repositories",
            files={
                "file": (
                    "sample.zip",
                    make_zip({"src/auth.py": content}),
                    "application/zip",
                )
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["repository_id"]

    def assert_error_envelope(self, response, status_code: int) -> None:
        self.assertEqual(response.status_code, status_code, response.text)
        self.assertEqual(set(response.json()), {"error"})
        self.assertEqual(set(response.json()["error"]), {"code", "message"})

    def test_upload_files_ask_and_review_flow_uses_real_search_adapter(self):
        repository_id = self.upload_repository()

        files = self.client.get(f"/repositories/{repository_id}/files")
        self.assertEqual(files.status_code, 200)
        self.assertEqual(
            files.json()["files"],
            [{"path": "src/auth.py", "size_bytes": len(SAMPLE_SOURCE.encode())}],
        )

        answer = self.client.post(
            f"/repositories/{repository_id}/ask",
            json={"question": "Where is authentication handled?"},
        )
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(
            answer.json()["sources"],
            [{"path": "src/auth.py", "start_line": 1, "end_line": 1}],
        )

        review = self.client.post(
            f"/repositories/{repository_id}/review",
            json={"focus": "authentication"},
        )
        self.assertEqual(review.status_code, 200, review.text)
        self.assertEqual(
            review.json()["findings"][0]["sources"],
            [{"path": "src/auth.py", "start_line": 1, "end_line": 1}],
        )

    def test_repository_not_found_uses_error_envelope(self):
        response = self.client.post(
            "/repositories/not-a-repository/ask",
            json={"question": "authentication"},
        )
        self.assert_error_envelope(response, 404)
        self.assertEqual(response.json()["error"]["code"], "repository_not_found")

    def test_cors_uses_configured_allowed_origins(self):
        response = self.client.options(
            "/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "http://localhost:5173",
        )

    def test_truncated_snippets_only_reference_visible_lines(self):
        snippet = CodeSnippet(
            path="src/example.py",
            start_line=10,
            end_line=11,
            content=("x" * (MAX_SNIPPET_CHARS - 1)) + "\nsecond line",
        )
        bounded = _bounded_snippets([snippet])
        self.assertEqual(bounded[0].end_line, 10)

    def test_no_search_matches_uses_error_envelope(self):
        repository_id = self.upload_repository("def greet():\n    return 'hello'\n")
        response = self.client.post(
            f"/repositories/{repository_id}/ask",
            json={"question": "authentication"},
        )
        self.assert_error_envelope(response, 422)
        self.assertEqual(response.json()["error"]["code"], "no_relevant_snippets")

    def test_invalid_request_uses_error_envelope(self):
        response = self.client.post(
            "/repositories/not-a-repository/ask",
            json={"question": ""},
        )
        self.assert_error_envelope(response, 422)
        self.assertEqual(response.json()["error"]["code"], "validation_error")

    def test_missing_llm_configuration_uses_error_envelope(self):
        main.app.dependency_overrides[get_llm_service] = lambda: LLMService(
            settings=Settings(llm_api_key=None, llm_model=None)
        )
        repository_id = self.upload_repository()
        response = self.client.post(
            f"/repositories/{repository_id}/ask",
            json={"question": "authentication"},
        )
        self.assert_error_envelope(response, 503)
        self.assertEqual(response.json()["error"]["code"], "llm_not_configured")

    def test_provider_failures_use_safe_error_envelopes(self):
        repository_id = self.upload_repository()
        for error, expected_code, status_code in (
            (LLMTimeoutError(), "llm_timeout", 504),
            (LLMUnavailableError(), "llm_unavailable", 503),
        ):
            with self.subTest(code=expected_code):
                main.app.dependency_overrides[get_llm_service] = lambda error=error: (
                    FailingLLM(error)
                )
                response = self.client.post(
                    f"/repositories/{repository_id}/ask",
                    json={"question": "authentication"},
                )
                self.assert_error_envelope(response, status_code)
                self.assertEqual(response.json()["error"]["code"], expected_code)
                self.assertNotIn("token", response.text)

    def test_invalid_llm_source_is_dropped_not_fatal(self):
        class InvalidSourceLLM(FakeLLM):
            async def generate_json(
                self, system_instruction, user_prompt, response_schema
            ):
                return {
                    "answer": "Unsupported citation.",
                    "sources": [
                        {"path": "../outside.py", "start_line": 1, "end_line": 1}
                    ],
                }

        main.app.dependency_overrides[get_llm_service] = lambda: InvalidSourceLLM()
        repository_id = self.upload_repository()
        response = self.client.post(
            f"/repositories/{repository_id}/ask",
            json={"question": "authentication"},
        )
        # One invented citation should not fail the whole answer.
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["sources"], [])

    def test_non_json_provider_content_maps_to_invalid_response(self):
        class InvalidContentProvider:
            async def generate(self, **kwargs):
                return None

        service = LLMService(
            settings=Settings(llm_api_key="test-key", llm_model="test-model"),
            provider=InvalidContentProvider(),
        )
        with self.assertRaises(LLMInvalidResponseError):
            asyncio.run(service.generate_json("system", "prompt", {"type": "object"}))


if __name__ == "__main__":
    unittest.main()
