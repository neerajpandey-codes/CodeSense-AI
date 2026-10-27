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
    async def handle_repository_search_error(
        request: Request, exc: RepositorySearchError
    ) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(HTTPException)
    async def handle_http_error(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        message = "Not found." if exc.status_code == 404 else "Request failed."
        return _error_response(exc.status_code, "http_error", message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            422, "validation_error", "Request validation failed."
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled application error")
        return _error_response(500, "internal_error", "Internal server error.")
