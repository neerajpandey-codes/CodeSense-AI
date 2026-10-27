import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import Request, Response
from openai import APIConnectionError, APIStatusError, APITimeoutError

from app.core.config import Settings
from app.services.llm_service import (
    LLMConfigurationError,
    LLMInvalidResponseError,
    LLMInvalidSchemaError,
    LLMService,
    LLMTimeoutError,
    LLMUnavailableError,
    _OpenAIProvider,
)

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


def make_service(
    provider: AsyncMock,
    *,
    api_key: str | None = "test-key",
    model: str | None = "test-model",
) -> LLMService:
    settings = Settings(
        llm_api_key=api_key,
        llm_model=model,
        llm_timeout_seconds=4,
    )
    return LLMService(settings=settings, provider=provider)


def test_generate_json_passes_inputs_to_provider_and_validates_result() -> None:
    provider = AsyncMock()
    provider.generate.return_value = '{"answer":"ready"}'
    service = make_service(provider)

    result = asyncio.run(
        service.generate_json(
            "Answer accurately.", "What is the status?", RESPONSE_SCHEMA
        )
    )

    assert result == {"answer": "ready"}
    provider.generate.assert_awaited_once_with(
        api_key="test-key",
        model="test-model",
        base_url=None,
        timeout_seconds=4,
        system_instruction="Answer accurately.",
        user_prompt="What is the status?",
        response_schema=RESPONSE_SCHEMA,
    )


@pytest.mark.parametrize(
    ("base_url", "expected_options"),
    [
        (None, {"api_key": "test-key", "timeout": 4}),
        (
            "https://api.groq.com/openai/v1",
            {
                "api_key": "test-key",
                "timeout": 4,
                "base_url": "https://api.groq.com/openai/v1",
            },
        ),
    ],
)
def test_openai_provider_selects_base_url_only_when_configured(
    monkeypatch: pytest.MonkeyPatch,
    base_url: str | None,
    expected_options: dict[str, object],
) -> None:
    completion = AsyncMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"answer":"ok"}'))]
        )
    )
    client_options: dict[str, object] = {}

    class FakeClient:
        chat = type(
            "Chat",
            (),
            {"completions": type("Completions", (), {"create": completion})()},
        )()

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    def fake_openai(**kwargs: object) -> FakeClient:
        client_options.update(kwargs)
        return FakeClient()

    monkeypatch.setattr("app.services.llm_service.AsyncOpenAI", fake_openai)
    provider = _OpenAIProvider()

    content = asyncio.run(
        provider.generate(
            api_key="test-key",
            model="openai/gpt-oss-20b",
            base_url=base_url,
            timeout_seconds=4,
            system_instruction="Return JSON.",
            user_prompt="Answer.",
            response_schema=RESPONSE_SCHEMA,
        )
    )

    assert content == '{"answer":"ok"}'
    assert client_options == expected_options
    assert completion.await_args.kwargs["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "response",
            "strict": False,
            "schema": RESPONSE_SCHEMA,
        },
    }


@pytest.mark.parametrize(
    ("api_key", "model"),
    [
        (None, "test-model"),
        (" ", "test-model"),
        ("test-key", None),
        ("test-key", ""),
    ],
)
def test_missing_configuration_does_not_call_provider(
    api_key: str | None, model: str | None
) -> None:
    provider = AsyncMock()
    service = make_service(provider, api_key=api_key, model=model)

    with pytest.raises(LLMConfigurationError):
        asyncio.run(service.generate_json("system", "prompt", RESPONSE_SCHEMA))

    provider.generate.assert_not_awaited()


@pytest.mark.parametrize(
    ("content", "error"),
    [
        ("not JSON", LLMInvalidResponseError),
        ('{"answer":42}', LLMInvalidResponseError),
    ],
)
def test_invalid_provider_output_is_rejected(
    content: str, error: type[Exception]
) -> None:
    provider = AsyncMock()
    provider.generate.return_value = content
    service = make_service(provider)

    with pytest.raises(error):
        asyncio.run(service.generate_json("system", "prompt", RESPONSE_SCHEMA))


def test_invalid_expected_schema_does_not_call_provider() -> None:
    provider = AsyncMock()
    service = make_service(provider)

    with pytest.raises(LLMInvalidSchemaError):
        asyncio.run(service.generate_json("system", "prompt", {"type": "unknown"}))

    provider.generate.assert_not_awaited()


def test_secret_api_key_is_not_in_settings_repr() -> None:
    settings = Settings(llm_api_key="test-key")

    assert "test-key" not in repr(settings)


@pytest.mark.parametrize(
    "provider_error",
    [LLMTimeoutError, LLMUnavailableError],
)
def test_provider_errors_remain_application_errors(
    provider_error: type[Exception],
) -> None:
    provider = AsyncMock()
    provider.generate.side_effect = provider_error()
    service = make_service(provider)

    with pytest.raises(provider_error) as raised:
        asyncio.run(
            service.generate_json(
                "private system prompt", "private prompt", RESPONSE_SCHEMA
            )
        )

    assert str(raised.value) == ""


@pytest.mark.parametrize(
    ("failure_kind", "expected_error"),
    [
        ("timeout", LLMTimeoutError),
        ("network", LLMUnavailableError),
        ("status", LLMUnavailableError),
    ],
)
def test_openai_failures_map_without_leaking_provider_details(
    monkeypatch: pytest.MonkeyPatch,
    failure_kind: str,
    expected_error: type[Exception],
) -> None:
    request = Request("POST", "https://provider.invalid")
    if failure_kind == "timeout":
        provider_error = APITimeoutError(request=request)
    elif failure_kind == "network":
        provider_error = APIConnectionError(
            message="sensitive provider detail",
            request=request,
        )
    else:
        provider_error = APIStatusError(
            message="sensitive provider detail",
            response=Response(503, request=request),
            body=None,
        )
    completion = AsyncMock(side_effect=provider_error)

    class FakeClient:
        chat = type(
            "Chat",
            (),
            {"completions": type("Completions", (), {"create": completion})()},
        )()

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(
        "app.services.llm_service.AsyncOpenAI",
        lambda **kwargs: FakeClient(),
    )
    provider = _OpenAIProvider()

    with pytest.raises(expected_error) as raised:
        asyncio.run(
            provider.generate(
                api_key="test-key",
                model="test-model",
                base_url=None,
                timeout_seconds=4,
                system_instruction="private system prompt",
                user_prompt="private prompt",
                response_schema=RESPONSE_SCHEMA,
            )
        )

    assert str(raised.value) == ""
    completion.assert_awaited_once()


def test_llm_errors_use_the_shared_json_error_response() -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    application = create_app(Settings())

    async def fail_request() -> None:
        raise LLMUnavailableError("sensitive provider detail")

    application.add_api_route("/llm-error", fail_request)
    response = TestClient(application).get("/llm-error")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "llm_unavailable",
            "message": "The language service is temporarily unavailable.",
        }
    }
    assert "sensitive" not in response.text
