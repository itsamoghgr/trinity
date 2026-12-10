"""Rules for what the portal in the browser reports: only logged-in people, at most a few reports a minute each.

The backend's own lines already say who called (user_id) and which request this is (request_id).
This module depends on no other module's service.
"""

import time
import uuid

from app.core.errors import TooManyRequestsError
from app.modules.client_logs.repository import ClientLogRepository
from app.modules.client_logs.schemas import ClientLogRequest

MAXIMUM_REPORTS_PER_MINUTE = 30
MAXIMUM_USER_AGENT_LENGTH = 300


class ClientLogService:
    def __init__(self, client_log_repository: ClientLogRepository) -> None:
        self.client_log_repository = client_log_repository

    def write_report(self, user_id: uuid.UUID, report: ClientLogRequest, user_agent: str | None) -> None:
        now = time.monotonic()
        if self.client_log_repository.count_reports_since(user_id, now - 60) >= MAXIMUM_REPORTS_PER_MINUTE:
            raise TooManyRequestsError("Too many reports. Try again in a minute.")
        self.client_log_repository.remember_report(user_id, now)
        self.client_log_repository.write_report(
            report.level.value,
            {
                "message": report.message,
                "page_path": report.page_path,
                "error_name": report.error_name,
                "stack": report.stack,
                "failed_request_id": report.failed_request_id,
                "user_agent": (user_agent or "")[:MAXIMUM_USER_AGENT_LENGTH] or None,
            },
        )
