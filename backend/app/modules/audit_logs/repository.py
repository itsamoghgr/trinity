"""Database queries for the audit log. Only AuditLogService uses this repository."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit_logs.models import AuditLogEntry
from app.modules.audit_logs.schemas import AuditTargetType


class AuditLogRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def add_entry(self, entry: AuditLogEntry) -> None:
        # Saved with the rest of the request's changes: if the action fails, the entry is not kept either.
        self.database_session.add(entry)
        await self.database_session.flush()

    async def list_entries(
        self,
        limit: int,
        before: uuid.UUID | None,
        target_type: AuditTargetType | None,
        target_id: uuid.UUID | None,
        actor_user_id: uuid.UUID | None,
    ) -> list[AuditLogEntry]:
        query = select(AuditLogEntry).order_by(AuditLogEntry.id.desc()).limit(limit)
        if before is not None:
            query = query.where(AuditLogEntry.id < before)
        if target_type is not None:
            query = query.where(AuditLogEntry.target_type == target_type.value)
        if target_id is not None:
            query = query.where(AuditLogEntry.target_id == target_id)
        if actor_user_id is not None:
            query = query.where(AuditLogEntry.actor_user_id == actor_user_id)
        return list(await self.database_session.scalars(query))
