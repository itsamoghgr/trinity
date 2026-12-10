"""Where browser reports go: the log output. Also remembers when each person last reported,
for the limit in ClientLogService. Only ClientLogService uses this repository.
"""

import uuid
from collections import defaultdict, deque
from typing import Any

from app.core.logging import get_logger

logger = get_logger("browser")

# Kept in memory, shared by every request: the backend runs as one process, and losing these times on a
# restart only lets a few more reports through.
recent_report_times_by_user: defaultdict[uuid.UUID, deque[float]] = defaultdict(deque)


class ClientLogRepository:
    def count_reports_since(self, user_id: uuid.UUID, since: float) -> int:
        report_times = recent_report_times_by_user[user_id]
        while report_times and report_times[0] < since:
            report_times.popleft()
        return len(report_times)

    def remember_report(self, user_id: uuid.UUID, reported_at: float) -> None:
        recent_report_times_by_user[user_id].append(reported_at)

    def write_report(self, level: str, fields: dict[str, Any]) -> None:
        write_line = logger.error if level == "error" else logger.warning
        write_line("browser.report", **fields)
