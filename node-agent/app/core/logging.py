"""Structured logs, the same as the backend's: one JSON object per line (LOG_FORMAT=json),
or a readable coloured line (LOG_FORMAT=console).

    configure_logging()       once, when the node-agent starts
    get_logger(__name__)      in any file that logs: logger.info("virtual_machine.ready", virtual_machine=...)
    RequestLoggingMiddleware  one line per request, with the backend's request id when it sent one

A VM created in the background keeps the request id of the request that asked for it, so the backend's and
this Mac's lines about one instance can be found with one id. Secret-looking fields are never written.
"""

import logging
import re
import secrets
import sys
import time
from typing import Any

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.configuration import get_settings

REQUEST_ID_HEADER = "X-Request-ID"
# Only a plain id from the backend is kept, so nobody can slip made-up text into the log through it.
VALID_REQUEST_ID = re.compile(r"^[0-9a-f]{16}$")
REMOVED_VALUE = "[removed]"
SECRET_FIELD_NAME_PARTS = ("password", "token", "secret", "authorization", "cookie", "api_key", "apikey")

get_logger = structlog.stdlib.get_logger
bind_log_context = structlog.contextvars.bind_contextvars
clear_log_context = structlog.contextvars.clear_contextvars

logger = get_logger(__name__)


def remove_secrets(_logger: Any, _method_name: str, event: dict[str, Any]) -> dict[str, Any]:
    # uvicorn adds a copy of its message with terminal colours: not needed next to the plain one.
    event.pop("color_message", None)
    for field_name in event:
        if any(part in field_name.lower() for part in SECRET_FIELD_NAME_PARTS):
            event[field_name] = REMOVED_VALUE
    return event


def configure_logging() -> None:
    settings = get_settings()

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.ExtraAdder(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        remove_secrets,
    ]
    if settings.log_format == "console":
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

    for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(uvicorn_logger_name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


class RequestLoggingMiddleware:
    """For every HTTP request: the backend's request id (or a new one) in the log context and in the
    X-Request-ID response header, and one line when it ends. A crash is logged once and answered with a 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        sent_request_id = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = sent_request_id if VALID_REQUEST_ID.match(sent_request_id) else secrets.token_hex(8)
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
            crash_response = JSONResponse(status_code=500, content={"detail": "The node-agent crashed."})
            await crash_response(scope, receive, send_with_request_id)
        finally:
            client = scope.get("client")
            fields = {
                "method": scope["method"],
                "path": scope["path"],
                "status_code": response_status_code,
                "duration_ms": round((time.perf_counter() - started_at) * 1000, 1),
                "client_ip": client[0] if client else None,
            }
            if response_status_code >= 500:
                logger.error("request.finished", **fields)
            elif response_status_code >= 400:
                logger.warning("request.finished", **fields)
            else:
                logger.info("request.finished", **fields)
