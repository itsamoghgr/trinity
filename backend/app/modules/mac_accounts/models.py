"""Database tables for people's own accounts on the Macs themselves (macOS, ssh). Only this module uses them."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtColumn


class MacAccount(CreatedAtColumn, Base):
    """A person's macOS account, the same on every Mac. Made the first time they have mac_accounts.use.

    The row stays after they lose access: the account is locked on every Mac at once, and its files are
    deleted after files_deleted_after. If they get access again, the same username comes back.
    """

    __tablename__ = "mac_accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    # The macOS short name, from the person's email, for example "amogh.ramagiri".
    username: Mapped[str] = mapped_column(unique=True)
    # When the person lost access (permission taken away, or disabled). None while they have it.
    access_ended_at: Mapped[datetime | None]
    # When the locked account and its files are deleted on every Mac. None while they have access.
    files_deleted_after: Mapped[datetime | None]


class MacAccountOnNode(Base):
    """The account as one Mac last reported it: locked or not, and how much memory and disk it takes there,
    or "missing" when creating it failed there. No row: the account is not on that Mac (not yet, or deleted)."""

    __tablename__ = "mac_accounts_on_nodes"
    __table_args__ = (CheckConstraint("state IN ('active', 'locked', 'missing')", name="state_allowed_values"),)

    mac_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mac_accounts.id", ondelete="CASCADE"), primary_key=True
    )
    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), primary_key=True)
    state: Mapped[str]
    # What the account's programs take now (resident memory).
    memory_in_megabytes: Mapped[int] = mapped_column(server_default="0")
    # The size of its home folder, measured now and then. None until first measured.
    disk_in_megabytes: Mapped[int | None]
    # Why the Mac could not create, lock or delete the account, in plain words.
    problem: Mapped[str | None]
    reported_at: Mapped[datetime]


class MacAccountNodeReport(Base):
    """When each Mac last reported its accounts, and a problem that concerns all of them on that Mac
    (for example setup-mac.sh has not set accounts up there yet)."""

    __tablename__ = "mac_account_node_reports"

    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), primary_key=True)
    problem: Mapped[str | None]
    reported_at: Mapped[datetime]


class MacAccessRequest(CreatedAtColumn, Base):
    """A person asking for an account on the Macs. Approving it gives them mac_accounts.use."""

    __tablename__ = "mac_access_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="status_allowed_values"),
        # One open request per person at a time; after a decision they may ask again.
        Index(
            "uq_mac_access_requests_user_id_while_pending",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Why they need it, in their own words. May be empty.
    reason: Mapped[str] = mapped_column(server_default="")
    status: Mapped[str] = mapped_column(server_default="pending", index=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None]
