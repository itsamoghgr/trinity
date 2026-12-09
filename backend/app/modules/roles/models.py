"""Database tables for roles and permissions. Only this module uses them."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, CreatedAndUpdatedAtColumns


class Permission(Base):
    __tablename__ = "permissions"

    key: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str]


class Role(CreatedAndUpdatedAtColumns, Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint("default_maximum_instances >= 0", name="default_maximum_instances_not_negative"),
        CheckConstraint("default_maximum_cpu_cores >= 0", name="default_maximum_cpu_cores_not_negative"),
        CheckConstraint(
            "default_maximum_memory_in_gigabytes >= 0", name="default_maximum_memory_in_gigabytes_not_negative"
        ),
        CheckConstraint(
            "default_maximum_disk_in_gigabytes >= 0", name="default_maximum_disk_in_gigabytes_not_negative"
        ),
        CheckConstraint(
            "instance_lifetime_in_days IS NULL OR instance_lifetime_in_days > 0",
            name="instance_lifetime_in_days_positive",
        ),
        CheckConstraint("deletion_grace_period_in_days >= 0", name="deletion_grace_period_in_days_not_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    name: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(server_default="")
    # The admin and employee roles: created by the first migration, cannot be renamed or deleted.
    is_system_role: Mapped[bool] = mapped_column(server_default=text("false"))

    # When true, people with this role have no limits, unless they have their own (see user_quota_overrides).
    # The default_maximum_* numbers are then kept but not used.
    has_no_limits: Mapped[bool] = mapped_column(server_default=text("false"))
    default_maximum_instances: Mapped[int]
    default_maximum_cpu_cores: Mapped[int]
    default_maximum_memory_in_gigabytes: Mapped[int]
    default_maximum_disk_in_gigabytes: Mapped[int]

    # Days until a new instance expires. Empty means instances of this role never expire.
    instance_lifetime_in_days: Mapped[int | None]
    # Days between an instance being stopped for expiry and being deleted.
    deletion_grace_period_in_days: Mapped[int]

    permission_links: Mapped[list["RolePermission"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def permission_keys(self) -> list[str]:
        return sorted(link.permission_key for link in self.permission_links)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_key: Mapped[str] = mapped_column(
        ForeignKey("permissions.key", ondelete="CASCADE"), primary_key=True
    )
