"""Database tables for users, their quota overrides and their permission overrides."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAndUpdatedAtColumns, CreatedAtColumn


class UserStatus(StrEnum):
    INVITED = "invited"  # approved, has not logged in yet
    ACTIVE = "active"
    DISABLED = "disabled"  # cannot log in; their instances are stopped, not deleted


class PermissionOverrideEffect(StrEnum):
    GRANT = "grant"
    DENY = "deny"


class User(CreatedAndUpdatedAtColumns, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("status IN ('invited', 'active', 'disabled')", name="status_allowed_values"),
    )

    # The same id Supabase Auth gave this person.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    full_name: Mapped[str]
    # RESTRICT: a role cannot be deleted while users still have it.
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(server_default=UserStatus.INVITED.value)
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    disabled_at: Mapped[datetime | None]


class UserQuotaOverride(CreatedAndUpdatedAtColumns, Base):
    """Per-person limits. An empty column means "use the role's default".

    has_no_limits switches every limit off for this person, whatever the role or the columns say.
    """

    __tablename__ = "user_quota_overrides"
    __table_args__ = (
        CheckConstraint("maximum_instances >= 0", name="maximum_instances_not_negative"),
        CheckConstraint("maximum_cpu_cores >= 0", name="maximum_cpu_cores_not_negative"),
        CheckConstraint("maximum_memory_in_gigabytes >= 0", name="maximum_memory_in_gigabytes_not_negative"),
        CheckConstraint("maximum_disk_in_gigabytes >= 0", name="maximum_disk_in_gigabytes_not_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    has_no_limits: Mapped[bool] = mapped_column(server_default=text("false"))
    maximum_instances: Mapped[int | None]
    maximum_cpu_cores: Mapped[int | None]
    maximum_memory_in_gigabytes: Mapped[int | None]
    maximum_disk_in_gigabytes: Mapped[int | None]
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class UserPermissionOverride(CreatedAtColumn, Base):
    """Gives one person a permission their role does not have, or takes one away."""

    __tablename__ = "user_permission_overrides"
    __table_args__ = (CheckConstraint("effect IN ('grant', 'deny')", name="effect_allowed_values"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    permission_key: Mapped[str] = mapped_column(
        ForeignKey("permissions.key", ondelete="CASCADE"), primary_key=True
    )
    effect: Mapped[str]
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
