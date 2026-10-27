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
from app.services.repository_search import CodeSnippet, RepositoryNotFoundError

SNIPPET = CodeSnippet(
    path="src/service.py",
    start_line=30,
    end_line=40,
    content="if value is None:\n    return\nuse(value)",
)
VALID_FINDING = {
    "severity": "high",
    "title": "Possible unchecked access",
    "description": "The value may be accessed without a preceding check.",
    "suggested_fix": "Validate the value before using it.",
    "sources": [
        {"path": "src/service.py", "start_line": 31, "end_line": 36}
    ],
}


def make_client(
    search: AsyncMock,
    llm: AsyncMock,
) -> TestClient:
    application = create_app(Settings())
    application.dependency_overrides[get_repository_search] = lambda: search
    application.dependency_overrides[get_llm_service] = lambda: llm
    return TestClient(application)


def test_review_returns_structured_findings_with_valid_sources() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "summary": "One potential issue was found.",
        "findings": [VALID_FINDING],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={"focus": "src/service.py"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "summary": "One potential issue was found.",
        "findings": [VALID_FINDING],
    }
    search.search.assert_awaited_once_with("repo-123", "src/service.py")
    llm.generate_json.assert_awaited_once()
    system_instruction, prompt, schema = llm.generate_json.await_args.args
    assert "evidence-based bugs" in system_instruction
    assert "Return JSON only" in system_instruction
    assert schema["properties"]["findings"]["items"]["properties"]["severity"][
        "enum"
    ] == ["low", "medium", "high"]
    assert "src/service.py" in prompt


def test_review_returns_empty_findings_when_no_issue_is_supported() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "summary": "No bugs found.",
        "findings": [],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={"focus": "   "},
    )

    assert response.status_code == 200
    assert response.json() == {
        "summary": "No supported issues found in the supplied snippets.",
        "findings": [],
    }
    search.search.assert_awaited_once_with(
        "repo-123", "potential bugs and correctness issues"
    )


def test_review_rejects_malformed_llm_response() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "summary": "A finding.",
        "findings": "not-a-list",
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "llm_invalid_response",
            "message": "The language service returned an invalid response.",
        }
    }


def test_review_maps_missing_llm_configuration_to_safe_error() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.side_effect = LLMConfigurationError("private config detail")

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "llm_not_configured",
            "message": "The language service is not configured.",
        }
    }
    assert "private config detail" not in response.text


def test_review_with_missing_key_fails_before_provider_call() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    application = create_app(Settings(llm_api_key=None, llm_model="test-model"))
    application.dependency_overrides[get_repository_search] = lambda: search
    application.dependency_overrides[get_llm_service] = lambda: LLMService(
        settings=Settings(llm_api_key=None, llm_model="test-model")
    )

    response = TestClient(application).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "llm_not_configured",
            "message": "The language service is not configured.",
        }
    }


def test_review_maps_invalid_llm_response_to_safe_error() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.side_effect = LLMInvalidResponseError(
        "private model output"
    )

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "llm_invalid_response",
            "message": "The language service returned an invalid response.",
        }
    }
    assert "private model output" not in response.text


def test_review_filters_findings_with_invalid_source_references() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    invalid_finding = {
        **VALID_FINDING,
        "sources": [
            {"path": "src/other.py", "start_line": 1, "end_line": 5}
        ],
    }
    llm.generate_json.return_value = {
        "summary": "A potential issue was found.",
        "findings": [invalid_finding, VALID_FINDING],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 200
    assert response.json()["findings"] == [VALID_FINDING]


def test_review_filters_source_ranges_outside_supplied_snippets() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "summary": "A potential issue was found.",
        "findings": [
            {
                **VALID_FINDING,
                "sources": [
                    {"path": "src/service.py", "start_line": 1, "end_line": 4}
                ],
            }
        ],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 200
    assert response.json() == {
        "summary": "No supported issues found in the supplied snippets.",
        "findings": [],
    }


def test_review_rejects_invalid_severity_as_invalid_llm_output() -> None:
    search = AsyncMock()
    search.search.return_value = [SNIPPET]
    llm = AsyncMock(spec=LLMService)
    llm.generate_json.return_value = {
        "summary": "A finding.",
        "findings": [{**VALID_FINDING, "severity": "critical"}],
    }

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "llm_invalid_response",
            "message": "The language service returned an invalid response.",
        }
    }


def test_review_returns_safe_error_for_no_snippets() -> None:
    search = AsyncMock()
    search.search.return_value = []
    llm = AsyncMock(spec=LLMService)

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={},
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "no_relevant_snippets",
            "message": "No relevant code snippets were found.",
        }
    }
    llm.generate_json.assert_not_awaited()


def test_review_maps_repository_and_provider_errors_safely() -> None:
    search = AsyncMock()
    search.search.side_effect = RepositoryNotFoundError("sensitive search error")
    llm = AsyncMock(spec=LLMService)
    client = make_client(search, llm)

    not_found = client.post("/repositories/missing/review", json={})
    assert not_found.status_code == 404
    assert not_found.json() == {
        "error": {
            "code": "repository_not_found",
            "message": "Repository not found.",
        }
    }
    assert "sensitive" not in not_found.text

    search.search.side_effect = None
    search.search.return_value = [SNIPPET]
    llm.generate_json.side_effect = LLMUnavailableError("sensitive provider error")
    provider_error = client.post("/repositories/repo-123/review", json={})
    assert provider_error.status_code == 503
    assert provider_error.json() == {
        "error": {
            "code": "llm_unavailable",
            "message": "The language service is temporarily unavailable.",
        }
    }
    assert "sensitive" not in provider_error.text


def test_review_invalid_request_uses_shared_validation_error() -> None:
    search = AsyncMock()
    llm = AsyncMock(spec=LLMService)

    response = make_client(search, llm).post(
        "/repositories/repo-123/review",
        json={"focus": "x" * 501},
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
