"""Database table for the Mac Studios (nodes). Only this module uses it."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAndUpdatedAtColumns


class Node(CreatedAndUpdatedAtColumns, Base):
    __tablename__ = "nodes"
    __table_args__ = (
        CheckConstraint("status IN ('online', 'offline', 'maintenance')", name="status_allowed_values"),
        CheckConstraint("instance_network IN ('private', 'bridged')", name="instance_network_allowed_values"),
        CheckConstraint("allocated_cpu_cores >= 0", name="allocated_cpu_cores_not_negative"),
        CheckConstraint("allocated_memory_in_gigabytes >= 0", name="allocated_memory_in_gigabytes_not_negative"),
        CheckConstraint("allocated_disk_in_gigabytes >= 0", name="allocated_disk_in_gigabytes_not_negative"),
        CheckConstraint(
            "inference_engine_state IN ('not_installed', 'off', 'starting', 'running', 'failed')",
            name="inference_engine_state_allowed_values",
        ),
        CheckConstraint(
            "language_model_memory_in_gigabytes >= 0", name="language_model_memory_in_gigabytes_not_negative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    name: Mapped[str] = mapped_column(unique=True)
    # Where the backend reaches this Mac's node-agent, for example http://192.168.1.21:7070
    agent_url: Mapped[str]
    # Shared secret: the backend sends it to the agent, the agent sends it back with heartbeats.
    # Stored as is (not hashed) because the backend has to send it.
    agent_token: Mapped[str]
    # The Mac's address on the office network (for the trinity-jump account, which the portal no longer offers).
    public_address: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="offline")
    # How instances on this Mac are reached, reported by the agent: "private" (through trinity-jump)
    # or "bridged" (each instance has its own address on the office network).
    instance_network: Mapped[str] = mapped_column(server_default="private")

    # Reported by the agent in every heartbeat.
    total_cpu_cores: Mapped[int] = mapped_column(server_default=text("0"))
    total_memory_in_gigabytes: Mapped[int] = mapped_column(server_default=text("0"))
    total_disk_in_gigabytes: Mapped[int] = mapped_column(server_default=text("0"))

    # Kept free for macOS itself (and the trinity-core VM on Mac #1).
    reserved_cpu_cores: Mapped[int] = mapped_column(server_default=text("2"))
    reserved_memory_in_gigabytes: Mapped[int] = mapped_column(server_default=text("8"))
    reserved_disk_in_gigabytes: Mapped[int] = mapped_column(server_default=text("50"))

    # Sum of the sizes of this Mac's instances that are not deleted.
    # Kept here (instead of counted from the instances table) so the nodes module does not need
    # the instances module, and so two people cannot take the last free space at the same moment.
    allocated_cpu_cores: Mapped[int] = mapped_column(server_default=text("0"))
    allocated_memory_in_gigabytes: Mapped[int] = mapped_column(server_default=text("0"))
    allocated_disk_in_gigabytes: Mapped[int] = mapped_column(server_default=text("0"))

    agent_version: Mapped[str | None]
    last_heartbeat_at: Mapped[datetime | None]

    # Copying database backups between Macs (setup-mac.sh sends both, with the agent token).
    # The macOS user this Mac runs Trinity as: Mac #1 copies backups to it over ssh.
    backup_copy_username: Mapped[str | None]
    # Only on Mac #1: the ssh key it copies backups with. The other Macs let it in, restricted to
    # dropping backup files. A public key, so not a secret.
    backup_copy_public_key: Mapped[str | None]

    # Language models: whether this Mac runs them, switched by an admin in the portal. The node-agent
    # reads it from every heartbeat answer and starts or stops exo to match.
    runs_language_models: Mapped[bool] = mapped_column(server_default=text("false"))
    # What the node-agent reports about exo in every heartbeat; None until it reports (older agents never do).
    inference_engine_state: Mapped[str | None]
    inference_engine_version: Mapped[str | None]
    inference_engine_problem: Mapped[str | None]
    # exo's own id for this Mac (its placements and state use it), as the node-agent last reported it.
    inference_engine_node_id: Mapped[str | None]
    # The Mac's address on the Thunderbolt cables, where the other Macs copy models from. None without cables.
    thunderbolt_address: Mapped[str | None]
    # Memory held by loaded language models on this Mac, kept like allocated_memory_in_gigabytes and in the same
    # locked row: instances and models share what is free, first come, first served.
    language_model_memory_in_gigabytes: Mapped[int] = mapped_column(server_default=text("0"))


class NodeJoinCode(Base):
    """The code that lets a Mac add itself to Trinity (setup-mac.sh node). Only ever one row:
    making a new code replaces it, so the old one stops working."""

    __tablename__ = "node_join_codes"
    __table_args__ = (CheckConstraint("id = 1", name="only_one_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, server_default=text("1"))
    # Stored as is (not hashed) because admins see it in the portal, like an agent token.
    code: Mapped[str]
    created_at: Mapped[datetime]
