import json
from typing import Any, Protocol

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from openai import APITimeoutError, AsyncOpenAI, OpenAIError

from app.core.config import Settings, get_settings


class LLMServiceError(Exception):
    status_code = 502
    code = "llm_error"
    message = "The language service could not complete the request."


class LLMConfigurationError(LLMServiceError):
    status_code = 503
    code = "llm_not_configured"
    message = (
        "AI is not configured on the backend. Set LLM_API_KEY and LLM_MODEL "
        "in backend/.env (copy backend/.env.example), then restart the "
        "backend. Upload, map and search work without it."
    )


class LLMTimeoutError(LLMServiceError):
    status_code = 504
    code = "llm_timeout"
    message = "The language service timed out."


class LLMUnavailableError(LLMServiceError):
    status_code = 503
    code = "llm_unavailable"
    message = "The language service is temporarily unavailable."


class LLMInvalidResponseError(LLMServiceError):
    status_code = 502
    code = "llm_invalid_response"
    message = "The language service returned an invalid response."


class LLMInvalidSchemaError(LLMServiceError):
    status_code = 422
    code = "llm_invalid_schema"
    message = "The expected response schema is invalid."


class _LLMProvider(Protocol):
    async def generate(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None,
        timeout_seconds: float,
        system_instruction: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> str: ...


class _OpenAIProvider:
    async def generate(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None,
        timeout_seconds: float,
        system_instruction: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> str:
        try:
            client_options: dict[str, Any] = {
                "api_key": api_key,
                "timeout": timeout_seconds,
            }
            if base_url:
                client_options["base_url"] = base_url
            async with AsyncOpenAI(**client_options) as client:
                response = await client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": "response",
                            "strict": False,
                            "schema": response_schema,
                        },
                    },
                )
        except APITimeoutError:
            raise LLMTimeoutError from None
        except OpenAIError:
            raise LLMUnavailableError from None

        if not response.choices or response.choices[0].message.content is None:
            raise LLMInvalidResponseError
        return response.choices[0].message.content


class LLMService:
    def __init__(
        self,
        settings: Settings | None = None,
        provider: _LLMProvider | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._provider = provider or _OpenAIProvider()

    async def generate_json(
        self,
        system_instruction: str,
        user_prompt: str,
        response_schema: dict[str, Any],
    ) -> Any:
        configured_api_key = self._settings.llm_api_key
        api_key = (
            configured_api_key.get_secret_value().strip()
            if configured_api_key
            else ""
        )
        model = (self._settings.llm_model or "").strip()
        if not api_key or not model:
            raise LLMConfigurationError

        if not isinstance(response_schema, dict):
            raise LLMInvalidSchemaError
        try:
            json.dumps(response_schema, allow_nan=False)
            Draft202012Validator.check_schema(response_schema)
        except (SchemaError, TypeError, ValueError):
            raise LLMInvalidSchemaError from None

        # One retry: providers occasionally return a transient error or
        # malformed JSON on the first attempt and succeed on the second,
        # which users otherwise see as a flaky "try again" failure.
        last_error: LLMServiceError | None = None
        for _attempt in range(2):
            try:
                content = await self._provider.generate(
                    api_key=api_key,
                    model=model,
                    base_url=self._settings.llm_base_url,
                    timeout_seconds=self._settings.llm_timeout_seconds,
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    response_schema=response_schema,
                )
                result = json.loads(content)
                Draft202012Validator(response_schema).validate(result)
                return result
            except LLMUnavailableError as exc:
                last_error = exc
            except (json.JSONDecodeError, TypeError, ValidationError):
                last_error = LLMInvalidResponseError()
        raise last_error or LLMInvalidResponseError
