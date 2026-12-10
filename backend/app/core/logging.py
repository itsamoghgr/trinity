"""Structured logs: every line is one JSON object (LOG_FORMAT=json), or a readable coloured line (LOG_FORMAT=console).

    configure_logging()            once, when the app, the Celery worker or celery-beat starts
    get_logger(__name__)           in any file that logs: logger.info("instance.created", instance_id=...)
    bind_log_context(user_id=...)  adds fields to every line logged later in this request or job
    RequestLoggingMiddleware       gives every request an id, returns it as X-Request-ID, logs one line per request

Logs from libraries (uvicorn, Celery, httpx) go through the same output, so all lines look alike.
Fields whose names point to secrets (passwords, tokens, codes) are replaced before anything is written.
"""

import logging
import secrets
import sys
import time
from typing import Any

import structlog
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.configuration import get_settings

REQUEST_ID_HEADER = "X-Request-ID"
REMOVED_VALUE = "[removed]"
# A field whose name contains one of these never has its value written.
SECRET_FIELD_NAME_PARTS = (
    "password",
    "token",
    "secret",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "join_code",
    "setup_code",
)
# Checked so often (by Docker, by people) that one line each would drown the rest.
QUIET_PATHS = {"/api/health"}

get_logger = structlog.stdlib.get_logger
bind_log_context = structlog.contextvars.bind_contextvars
clear_log_context = structlog.contextvars.clear_contextvars

logger = get_logger(__name__)


def get_request_id() -> str | None:
    """The id of the request (or of the request that queued the job) being handled now, if any."""
    return structlog.contextvars.get_contextvars().get("request_id")


def remove_secrets(_logger: Any, _method_name: str, event: dict[str, Any]) -> dict[str, Any]:
    # uvicorn adds a copy of its message with terminal colours: not needed next to the plain one.
    event.pop("color_message", None)
    for field_name in event:
        if any(part in field_name.lower() for part in SECRET_FIELD_NAME_PARTS):
            event[field_name] = REMOVED_VALUE
    return event


def configure_logging() -> None:
    settings = get_settings()

    # Run for every line, from structlog or from standard logging.
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.ExtraAdder(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        remove_secrets,
    ]
    if settings.log_format == "console":
        # Shows exceptions itself, nicely formatted.
        final_processors: list[Any] = [structlog.dev.ConsoleRenderer()]
    else:
        final_processors = [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]

    structlog.configure(
        processors=[*shared_processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *final_processors],
        )
    )
    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(settings.log_level.upper())

    # uvicorn brings its own handlers: send its lines through ours instead.
    for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(uvicorn_logger_name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    # RequestLoggingMiddleware writes a better line for every request.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


class RequestLoggingMiddleware:
    """For every HTTP request: a new id in the log context and in the X-Request-ID response header,
    and one line when it ends (method, path, status, duration, client address, user).

    A request that crashes is logged once, with its traceback, and answered with a 500 that still carries
    the request id, so the person can quote it.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = secrets.token_hex(8)
        clear_log_context()
        bind_log_context(request_id=request_id)
        started_at = time.perf_counter()
        response_status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal response_status_code, response_started
            if message["type"] == "http.response.start":
                response_status_code = message["status"]
                response_started = True
                MutableHeaders(scope=message).append(REQUEST_ID_HEADER, request_id)
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception("request.crashed")
            if response_started:
                raise
            crash_response = JSONResponse(
                status_code=500, content={"detail": "Something went wrong on the Trinity server."}
            )
            await crash_response(scope, receive, send_with_request_id)
        finally:
            self._log_request(scope, response_status_code, started_at)

    @staticmethod
    def _log_request(scope: Scope, status_code: int, started_at: float) -> None:
        path = scope["path"]
        client = scope.get("client")
        fields = {
            "method": scope["method"],
            # Without the query string, which may carry codes.
            "path": path,
            "status_code": status_code,
            "duration_ms": round((time.perf_counter() - started_at) * 1000, 1),
            "client_ip": client[0] if client else None,
        }
        if path in QUIET_PATHS:
            logger.debug("request.finished", **fields)
        elif status_code >= 500:
            logger.error("request.finished", **fields)
        elif status_code >= 400:
            logger.warning("request.finished", **fields)
        else:
            logger.info("request.finished", **fields)
