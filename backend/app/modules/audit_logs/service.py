"""Business rules for the audit log: other services record what was done; people with audit_logs.view read it.

Other modules call this service. They never use this module's repository or models directly.
This service depends on no other module, so every module can use it without a loop.
"""

import uuid
from typing import Any

from app.modules.audit_logs.models import AuditLogEntry
from app.modules.audit_logs.repository import AuditLogRepository
from app.modules.audit_logs.schemas import (
    AuditAction,
    AuditActor,
    AuditLogEntryResponse,
    AuditLogPage,
    AuditTargetType,
)

MAXIMUM_PAGE_SIZE = 200


class AuditLogService:
    def __init__(self, audit_log_repository: AuditLogRepository) -> None:
        self.audit_log_repository = audit_log_repository

    async def record(
        self,
        actor: AuditActor | None,
        action: AuditAction,
        target_id: uuid.UUID | None,
        target_name: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Adds one entry. actor is None when Trinity itself acted. details must be JSON-friendly."""
        await self.audit_log_repository.add_entry(
            AuditLogEntry(
                actor_user_id=actor.id if actor else None,
                actor_email=actor.email if actor else None,
                action=action.value,
                target_type=action.value.split(".", 1)[0],
                target_id=target_id,
                target_name=target_name,
                details=details or {},
            )
        )

    async def list_entries(
        self,
        limit: int,
        before: uuid.UUID | None = None,
        target_type: AuditTargetType | None = None,
        target_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> AuditLogPage:
        page_size = max(1, min(limit, MAXIMUM_PAGE_SIZE))
        # One extra row tells whether there is an older page.
        entries = await self.audit_log_repository.list_entries(
            page_size + 1, before, target_type, target_id, actor_user_id
        )
        has_older_page = len(entries) > page_size
        entries = entries[:page_size]
        return AuditLogPage(
            entries=[AuditLogEntryResponse.model_validate(entry) for entry in entries],
            next_before=entries[-1].id if has_older_page else None,
        )

    @staticmethod
    def describe_changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
        """{"field": {"from": old, "to": new}} for every field whose value changed."""
        return {
            field_name: {"from": before.get(field_name), "to": new_value}
            for field_name, new_value in after.items()
            if before.get(field_name) != new_value
        }
