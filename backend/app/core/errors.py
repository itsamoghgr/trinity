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


class ExternalServiceError(TrinityError):
    """A service we depend on (Supabase Auth, a node-agent) failed."""

    status_code = status.HTTP_502_BAD_GATEWAY


async def handle_trinity_error(request: Request, error: TrinityError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if isinstance(error, AuthenticationError) else None
    return JSONResponse(status_code=error.status_code, content={"detail": error.message}, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(TrinityError, handle_trinity_error)
