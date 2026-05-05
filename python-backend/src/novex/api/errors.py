from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status

from pivot.api.envelope import error_envelope


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    @classmethod
    def database_not_configured(cls) -> "ApiError":
        return cls(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "database_not_configured",
            "DATABASE_URL is not configured for this backend instance",
        )

    @classmethod
    def database(cls, message: str) -> "ApiError":
        return cls(status.HTTP_500_INTERNAL_SERVER_ERROR, "database_error", message)

    @classmethod
    def permission_denied(cls, reason: str) -> "ApiError":
        return cls(status.HTTP_403_FORBIDDEN, "permission_denied", reason)

    @classmethod
    def not_found(cls, code: str, message: str) -> "ApiError":
        return cls(status.HTTP_404_NOT_FOUND, code, message)

    @classmethod
    def bad_request(cls, code: str, message: str) -> "ApiError":
        return cls(status.HTTP_400_BAD_REQUEST, code, message)


async def api_error_handler(_request: Request, error: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content=error_envelope(error.code, error.message),
    )


async def validation_error_handler(
    _request: Request,
    error: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=error_envelope("invalid_request", str(error)),
    )
