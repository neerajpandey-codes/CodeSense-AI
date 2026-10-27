import json
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.routes import get_llm_service, get_repository_search
from app.core.config import Settings
from app.main import create_app
from app.services.llm_service import (
    LLMConfigurationError,
    LLMInvalidResponseError,
    LLMService,
    LLMUnavailableError,
)
from app.services.repository_search import (
    CodeSnippet,
    RepositoryNotFoundError,
)


def make_client(
    search: AsyncMock,
    llm: AsyncMock,
) -> TestClient:
    application = create_app(Settings())
    application.dependency_overrides[get_repository_search] = lambda: search
    application.dependency_overrides[get_llm_service] = lambda: llm
    return TestClient(application)


def test_ask_returns_answer_with_only_supplied_sources() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path="src/auth.py",
            start_line=12,
            end_line=28,
            content="def authenticate():\n    return True",
        )
    ]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "answer": "Authentication is handled by authenticate().",
        "sources": [
            {"path": "src/auth.py", "start_line": 12, "end_line": 28}
        ],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Authentication is handled by authenticate().",
        "sources": [
            {"path": "src/auth.py", "start_line": 12, "end_line": 28}
        ],
    }
    search.search.assert_awaited_once_with(
        "repo-123", "Where is authentication handled?"
    )
    llm.generate_json.assert_awaited_once()
    system_instruction, user_prompt, response_schema = (
        llm.generate_json.await_args.args
    )
    assert "only from the supplied code snippets" in system_instruction
    assert "Do not invent files" in system_instruction
    assert json.loads(user_prompt)["snippets"][0]["content"] == (
        "def authenticate():\n    return True"
    )
    assert response_schema["required"] == ["answer", "sources"]


def test_ask_caps_snippet_count_and_context_size() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path=f"src/file_{index}.py",
            start_line=1,
            end_line=1,
            content="x" * 3000,
        )
        for index in range(8)
    ]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {"answer": "No match.", "sources": []}

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 200
    _, prompt, _ = llm.generate_json.await_args.args
    snippets = json.loads(prompt)["snippets"]
    assert len(snippets) == 5
    assert sum(len(snippet["content"]) for snippet in snippets) == 12000


def test_ask_returns_consistent_error_when_search_has_no_results() -> None:
    search = AsyncMock()
    search.search.return_value = []
    llm = AsyncMock(spec=LLMService)

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "no_relevant_snippets",
            "message": "No relevant code snippets were found.",
        }
    }
    llm.generate_json.assert_not_awaited()


def test_ask_returns_not_found_when_search_reports_missing_repository() -> None:
    search = AsyncMock()
    search.search.side_effect = RepositoryNotFoundError("private search detail")
    llm = AsyncMock(spec=LLMService)

    response = make_client(search, llm).post(
        "/repositories/missing/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "repository_not_found",
            "message": "Repository not found.",
        }
    }
    assert "private search detail" not in response.text
    llm.generate_json.assert_not_awaited()


def test_ask_returns_safe_error_when_search_adapter_is_not_registered() -> None:
    response = TestClient(create_app(Settings())).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "repository_search_unavailable",
            "message": "Repository search is temporarily unavailable.",
        }
    }


def test_ask_rejects_llm_source_not_present_in_search_results() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path="src/auth.py",
            start_line=12,
            end_line=28,
            content="def authenticate():\n    return True",
        )
    ]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "answer": "Authentication is handled elsewhere.",
        "sources": [
            {"path": "src/other.py", "start_line": 1, "end_line": 10}
        ],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "llm_invalid_response",
            "message": "The language service returned an invalid response.",
        }
    }


def test_ask_maps_llm_failure_to_safe_error_response() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path="src/auth.py",
            start_line=12,
            end_line=28,
            content="def authenticate():\n    return True",
        )
    ]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.side_effect = LLMUnavailableError(
        "private provider detail"
    )

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "llm_unavailable",
            "message": "The language service is temporarily unavailable.",
        }
    }
    assert "private provider detail" not in response.text


def test_ask_maps_missing_llm_configuration_to_safe_error() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path="src/auth.py",
            start_line=12,
            end_line=28,
            content="def authenticate():\n    return True",
        )
    ]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.side_effect = LLMConfigurationError("private config detail")

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "llm_not_configured",
            "message": "The language service is not configured.",
        }
    }
    assert "private config detail" not in response.text


def test_ask_with_missing_key_fails_before_provider_call() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path="src/auth.py",
            start_line=12,
            end_line=28,
            content="def authenticate():\n    return True",
        )
    ]
    application = create_app(Settings(llm_api_key=None, llm_model="test-model"))
    application.dependency_overrides[get_repository_search] = lambda: search
    application.dependency_overrides[get_llm_service] = lambda: LLMService(
        settings=Settings(llm_api_key=None, llm_model="test-model")
    )

    response = TestClient(application).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "llm_not_configured",
            "message": "The language service is not configured.",
        }
    }


def test_ask_maps_invalid_llm_response_to_shared_error() -> None:
    search = AsyncMock()
    search.search.return_value = [
        CodeSnippet(
            path="src/auth.py",
            start_line=12,
            end_line=28,
            content="def authenticate():\n    return True",
        )
    ]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.side_effect = LLMInvalidResponseError(
        "private model output"
    )

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": "Where is authentication handled?"},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "llm_invalid_response",
            "message": "The language service returned an invalid response.",
        }
    }
    assert "private model output" not in response.text


def test_ask_invalid_request_uses_consistent_error_format() -> None:
    search = AsyncMock()
    llm = AsyncMock(spec=LLMService)

    response = make_client(search, llm).post(
        "/repositories/repo-123/ask",
        json={"question": ""},
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "validation_error",
            "message": "Request validation failed.",
        }
    }
    search.search.assert_not_awaited()
    llm.generate_json.assert_not_awaited()
