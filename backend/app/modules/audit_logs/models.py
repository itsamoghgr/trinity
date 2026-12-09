"""Database table for the audit log: who did what, and when. Only this module uses it."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtColumn


class AuditLogEntry(CreatedAtColumn, Base):
    """Entries are only ever added, never changed or deleted by Trinity."""

    __tablename__ = "audit_log_entries"

    # uuidv7 ids grow over time, so ordering by id is ordering by time.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    # Empty when Trinity itself acted, for example a background job or the first-admin command.
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Kept as text too, so the entry still says who it was if the account is later removed.
    actor_email: Mapped[str | None]
    # For example "user.disabled" or "instance.created"; see AuditAction.
    action: Mapped[str] = mapped_column(index=True)
    # "user", "role", "node", "access_request" or "instance".
    target_type: Mapped[str] = mapped_column(index=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    # The target's name or email at the time, so the entry stays readable after renames or deletes.
    target_name: Mapped[str]
    # What changed, for example {"role": {"from": "employee", "to": "admin"}}.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
