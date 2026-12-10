"""Errors that services raise, and how they become HTTP responses (same style as the backend)."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class NodeAgentError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AuthenticationError(NodeAgentError):
    status_code = status.HTTP_401_UNAUTHORIZED


class NotFoundError(NodeAgentError):
    status_code = status.HTTP_404_NOT_FOUND


class ConflictError(NodeAgentError):
    status_code = status.HTTP_409_CONFLICT


class TartCommandError(NodeAgentError):
    """A tart command failed on this Mac."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR


class InferenceEngineError(NodeAgentError):
    """exo, the language model engine on this Mac, is not there or does not answer."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE


async def handle_node_agent_error(request: Request, error: NodeAgentError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, content={"detail": error.message})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(NodeAgentError, handle_node_agent_error)
