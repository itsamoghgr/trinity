"""Database tables for instances (VMs), the base images they are created from, who they are shared with,
which of the owner's SSH keys may log in, and the ports opened in its firewall. Only this module uses them."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, func, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.core.database import Base, CreatedAndUpdatedAtColumns, CreatedAtColumn


class InstanceImage(CreatedAtColumn, Base):
    __tablename__ = "instance_images"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    name: Mapped[str] = mapped_column(unique=True)
    # The Tart image to clone, for example ghcr.io/cirruslabs/ubuntu:24.04
    tart_image: Mapped[str]
    # The user that exists inside the image; people log in as this user.
    default_username: Mapped[str]
    minimum_disk_in_gigabytes: Mapped[int]
    is_enabled: Mapped[bool] = mapped_column(server_default=text("true"))


class Instance(CreatedAndUpdatedAtColumns, Base):
    __tablename__ = "instances"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'creating', 'starting', 'running', 'stopping', 'stopped', "
            "'deleting', 'deleted', 'failed')",
            name="status_allowed_values",
        ),
        CheckConstraint("cpu_cores > 0", name="cpu_cores_positive"),
        CheckConstraint("memory_in_gigabytes > 0", name="memory_in_gigabytes_positive"),
        CheckConstraint("disk_in_gigabytes > 0", name="disk_in_gigabytes_positive"),
        # A person cannot have two instances with the same name, but may reuse the name of a deleted one.
        Index(
            "uq_instances_owner_user_id_name_not_deleted",
            "owner_user_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    name: Mapped[str]
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    # Empty once the Mac is removed (only possible after its instances were deleted).
    node_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("nodes.id", ondelete="SET NULL"), index=True)
    image_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instance_images.id", ondelete="RESTRICT"))

    cpu_cores: Mapped[int]
    memory_in_gigabytes: Mapped[int]
    disk_in_gigabytes: Mapped[int]

    status: Mapped[str] = mapped_column(server_default="pending")
    # Set by itself whenever the status changes (see below); the portal counts the time since then.
    status_changed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # While creating: the node-agent's current step, and the base image download percentage when Tart reports it.
    # Kept after a failure, so it shows where creating stopped.
    creation_step: Mapped[str | None]
    download_percent: Mapped[int | None]
    # The VM's name in Tart on the Mac: "trinity-<instance id>". Never typed by a person.
    tart_vm_name: Mapped[str] = mapped_column(unique=True)
    ip_address: Mapped[str | None] = mapped_column(INET)
    failure_message: Mapped[str | None]

    # Empty means it never expires (the owner's role has no lifetime).
    expires_at: Mapped[datetime | None]
    # Set when disabling the owner stopped this instance, so enabling them starts it again.
    restart_when_owner_enabled: Mapped[bool] = mapped_column(server_default=text("false"))

    last_started_at: Mapped[datetime | None]
    last_stopped_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]

    @validates("status")
    def remember_when_status_changed(self, field_name: str, new_status: str) -> str:
        if new_status != self.status:
            self.status_changed_at = datetime.now(UTC)
        return new_status


class InstanceShare(CreatedAtColumn, Base):
    """A person the owner shared an instance with: they may log in to it over SSH, nothing more."""

    __tablename__ = "instance_shares"

    instance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instances.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    shared_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class InstanceSshKey(CreatedAtColumn, Base):
    """One of the owner's SSH keys that may log in to the instance. The owner chooses them;
    people the instance is shared with log in with all of their own keys."""

    __tablename__ = "instance_ssh_keys"

    instance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instances.id", ondelete="CASCADE"), primary_key=True)
    ssh_key_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ssh_keys.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class InstanceOpenPort(CreatedAtColumn, Base):
    """A TCP port the owner opened in a bridged instance's firewall, so others on the network can reach it.
    ssh (22) is always open and never listed."""

    __tablename__ = "instance_open_ports"
    __table_args__ = (CheckConstraint("port BETWEEN 1 AND 65535 AND port <> 22", name="port_allowed"),)

    instance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instances.id", ondelete="CASCADE"), primary_key=True)
    port: Mapped[int] = mapped_column(primary_key=True)
    # What runs there, for example "web app". Optional.
    name: Mapped[str | None]
