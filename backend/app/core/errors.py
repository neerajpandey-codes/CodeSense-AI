import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.schemas.errors import ErrorDetail, ErrorResponse
from app.services.llm_service import LLMServiceError
from app.services.repository_search import RepositorySearchError

logger = logging.getLogger(__name__)


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message)
    ).model_dump()
    return JSONResponse(status_code=status_code, content=body)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(LLMServiceError)
    async def handle_llm_error(
        request: Request, exc: LLMServiceError
    ) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RepositorySearchError)
    async def handle_search_error(
        request: Request, exc: RepositorySearchError
    ) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(HTTPException)
    async def handle_http_error(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        # Surface our own safe, user-facing detail (e.g. why a ZIP was
        # rejected) instead of a generic "Request failed." that left users
        # guessing at demo time. Server errors stay generic.
        if (
            exc.status_code < 500
            and isinstance(exc.detail, str)
            and 0 < len(exc.detail) <= 500
        ):
            message = exc.detail
        elif exc.status_code == 404:
            message = "Not found."
        else:
            message = "Request failed."
        return _error_response(exc.status_code, "http_error", message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        if errors:
            first = errors[0]
            location = ".".join(
                str(part) for part in first.get("loc", ()) if part != "body"
            )
            detail = str(first.get("msg") or "Invalid value")
            message = f"{location}: {detail}" if location else detail
        else:
            message = "Request validation failed."
        return _error_response(422, "validation_error", message[:500])

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled application error")
        return _error_response(500, "internal_error", "Internal server error.")
