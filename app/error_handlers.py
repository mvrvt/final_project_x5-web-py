import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.domain_errors import (
    AuthenticationError,
    ConflictError,
    DomainError,
    ForbiddenError,
    InvalidRequestError,
    NotFoundError,
    ValidationError,
)
from app.schemas.errors import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)

STATUS_CODES = {
    AuthenticationError: 401,
    ForbiddenError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    ValidationError: 422,
    InvalidRequestError: 400,
}


def make_error(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            details=details or [],
            request_id=str(uuid4()),
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(),
        headers=headers,
    )


async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    status_code = STATUS_CODES.get(type(exc), 500)
    return make_error(
        status_code,
        exc.code,
        exc.message,
        exc.details,
        headers={"WWW-Authenticate": "Bearer"} if status_code == 401 else None,
    )


async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = []
    for error in exc.errors():
        if error["type"] == "json_invalid":
            return make_error(400, "INVALID_REQUEST", "Некорректный JSON")
        field = ""
        for part in error["loc"][1:]:
            if isinstance(part, int):
                field += f"[{part}]"
            else:
                field += f".{part}" if field else str(part)
        details.append(
            {
                "field": field,
                "issue": "required" if error["type"] == "missing" else error["type"],
                "message": error["msg"],
            }
        )
    return make_error(422, "VALIDATION_ERROR", "Некорректные данные запроса", details)


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    codes = {
        400: "INVALID_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
    }
    return make_error(
        exc.status_code,
        codes.get(exc.status_code, "HTTP_ERROR"),
        "Не удалось выполнить запрос",
        headers=exc.headers,
    )


async def handle_internal_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Internal server error", exc_info=exc)
    return make_error(500, "INTERNAL_ERROR", "Внутренняя ошибка сервера")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, handle_domain_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(Exception, handle_internal_error)
