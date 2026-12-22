import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import Settings
from app.services.llm_service import LLMService, _OpenAIProvider

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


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


def test_llm_service_parses_and_validates_mocked_json() -> None:
    provider = AsyncMock()
    provider.generate.return_value = '{"answer":"ready"}'
    service = LLMService(
        settings=Settings(
            llm_api_key="test-key",
            llm_model="openai/gpt-oss-20b",
            llm_base_url="https://api.groq.com/openai/v1",
            llm_timeout_seconds=4,
        ),
        provider=provider,
    )

    result = asyncio.run(
        service.generate_json(
            "Answer accurately.", "What is the status?", RESPONSE_SCHEMA
        )
    )

    assert result == {"answer": "ready"}
    provider.generate.assert_awaited_once_with(
        api_key="test-key",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        timeout_seconds=4,
        system_instruction="Answer accurately.",
        user_prompt="What is the status?",
        response_schema=RESPONSE_SCHEMA,
    )


def test_llm_service_retries_once_after_invalid_json() -> None:
    provider = AsyncMock()
    provider.generate.side_effect = ["not json", '{"answer":"ready"}']
    service = LLMService(
        settings=Settings(
            llm_api_key="test-key",
            llm_model="openai/gpt-oss-20b",
            llm_base_url="https://api.groq.com/openai/v1",
            llm_timeout_seconds=4,
        ),
        provider=provider,
    )
    result = asyncio.run(
        service.generate_json("Answer.", "Status?", RESPONSE_SCHEMA)
    )
    assert result == {"answer": "ready"}
    assert provider.generate.await_count == 2
