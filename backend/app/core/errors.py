"""Errors that services raise, and how they become HTTP responses.

Services never raise HTTP errors themselves: they raise one of these,
and the handler registered in main.py turns it into the right status code.
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class TrinityError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidRequestError(TrinityError):
    status_code = status.HTTP_400_BAD_REQUEST


class AuthenticationError(TrinityError):
    """No login token, or the token is invalid or expired."""

    status_code = status.HTTP_401_UNAUTHORIZED


class PermissionDeniedError(TrinityError):
    """Logged in, but not allowed to do this."""

    status_code = status.HTTP_403_FORBIDDEN


class NotFoundError(TrinityError):
    status_code = status.HTTP_404_NOT_FOUND


class ConflictError(TrinityError):
    """The request clashes with the current state, for example removing the last admin."""

    status_code = status.HTTP_409_CONFLICT


class TooManyRequestsError(TrinityError):
    """The same person asked too often in a short time."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS


class ServiceBusyError(TrinityError):
    """Not now: for example no Mac has the memory free for a model. Worth trying again later."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    retry_after_in_seconds = 60


class ExternalServiceError(TrinityError):
    """A service we depend on (Supabase Auth, a node-agent) failed."""

    status_code = status.HTTP_502_BAD_GATEWAY


# The language model gateway answers errors the way OpenAI's API does, so OpenAI's SDKs and tools show them.
GATEWAY_PATH_PREFIX = "/v1/"
OPENAI_ERROR_TYPES = {
    status.HTTP_400_BAD_REQUEST: "invalid_request_error",
    status.HTTP_401_UNAUTHORIZED: "authentication_error",
    status.HTTP_403_FORBIDDEN: "permission_error",
    status.HTTP_404_NOT_FOUND: "not_found_error",
    status.HTTP_409_CONFLICT: "invalid_request_error",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limit_error",
    status.HTTP_503_SERVICE_UNAVAILABLE: "overloaded_error",
}


def gateway_error_body(status_code: int, message: str) -> dict:
    return {"error": {"message": message, "type": OPENAI_ERROR_TYPES.get(status_code, "api_error"), "code": None}}


async def handle_trinity_error(request: Request, error: TrinityError) -> JSONResponse:
    headers: dict[str, str] = {}
    if isinstance(error, AuthenticationError):
        headers["WWW-Authenticate"] = "Bearer"
    if isinstance(error, ServiceBusyError):
        headers["Retry-After"] = str(error.retry_after_in_seconds)
    if request.url.path.startswith(GATEWAY_PATH_PREFIX):
        content = gateway_error_body(error.status_code, error.message)
    else:
        content = {"detail": error.message}
    return JSONResponse(status_code=error.status_code, content=content, headers=headers or None)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(TrinityError, handle_trinity_error)
