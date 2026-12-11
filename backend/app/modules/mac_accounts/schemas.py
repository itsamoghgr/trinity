"""Request and response shapes for people's own accounts on the Macs, and what the node-agents send and get.

The node-agent's side is node-agent/app/modules/mac_accounts/schemas.py; the two must match.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
ReportedText = Annotated[str, StringConstraints(max_length=1000)]
# A macOS short name as Trinity makes them: lowercase letters, numbers, dots, dashes and underscores.
MacUsername = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9._-]{0,30}$")]
# How long a locked account's files stay on the Macs before they are deleted.
DAYS_BEFORE_FILES_ARE_DELETED = 30


class MacAccessRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class MacAccountStatus(StrEnum):
    """What the portal shows for a person's account."""

    # They have access: the account works on every Mac.
    ACTIVE = "active"
    # They lost access: locked on every Mac, its files kept until files_deleted_after.
    LOCKED = "locked"
    # Deleted on every Mac, files and all. The username stays theirs.
    DELETED = "deleted"


class PlannedAccountState(StrEnum):
    """What a Mac should do with an account."""

    ACTIVE = "active"
    LOCKED = "locked"
    DELETED = "deleted"


class ReportedAccountState(StrEnum):
    """How an account stands on a Mac, as its node-agent reports it."""

    ACTIVE = "active"
    LOCKED = "locked"
    # Not on the Mac, because creating it failed there (the problem says why).
    MISSING = "missing"


# ── The node-agent's report and plan ──────────────────────────────────────────


class MacAccountReport(BaseModel):
    """One Trinity account as it is on the Mac now."""

    username: MacUsername
    state: ReportedAccountState
    memory_in_megabytes: Annotated[int, Field(ge=0)] = 0
    disk_in_megabytes: Annotated[int, Field(ge=0)] | None = None
    problem: ReportedText | None = None


class MacAccountSyncRequest(BaseModel):
    """Every Trinity account on the Mac, and a problem that stops the Mac handling accounts at all."""

    accounts: list[MacAccountReport] = []
    problem: ReportedText | None = None


class PlannedMacAccount(BaseModel):
    username: str
    # Shown in macOS (and by `finger`): the person's name.
    full_name: str
    state: PlannedAccountState


class MacAccountSyncResponse(BaseModel):
    """Every account Trinity ever made: the Mac creates, unlocks, locks or deletes until it matches."""

    accounts: list[PlannedMacAccount]


# ── The person's own page ────────────────────────────────────────────────────


class MacForShell(BaseModel):
    """A Mac as people with an account see it: where to ssh, and how busy it is."""

    id: uuid.UUID
    name: str
    address: str
    is_online: bool
    total_memory_in_gigabytes: int
    free_memory_in_gigabytes: int
    # This person's account on that Mac: None when the Mac has not created it yet.
    account_state: ReportedAccountState | None = None
    problem: str | None = None


class MacAccessRequestCreateRequest(BaseModel):
    reason: Reason = ""


class MacAccessRequestResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    reason: str
    status: MacAccessRequestStatus
    reviewed_by_user_id: uuid.UUID | None
    reviewed_at: datetime | None
    created_at: datetime


class MyMacAccessResponse(BaseModel):
    has_access: bool
    # Their macOS username, once they have (or had) an account.
    username: str | None = None
    account_status: MacAccountStatus | None = None
    # For a locked account: when its files are deleted.
    files_deleted_after: datetime | None = None
    # Only for people with access: the Macs to ssh to.
    macs: list[MacForShell] = []
    # Their newest request, so the page can say it is waiting or was rejected.
    latest_request: MacAccessRequestResponse | None = None


# ── For people with mac_accounts.manage ──────────────────────────────────────


class MacAccountOnMac(BaseModel):
    node_id: uuid.UUID
    node_name: str
    state: ReportedAccountState
    memory_in_megabytes: int
    disk_in_megabytes: int | None
    problem: str | None
    reported_at: datetime


class MacAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    username: str
    status: MacAccountStatus
    access_ended_at: datetime | None
    files_deleted_after: datetime | None
    created_at: datetime
    on_macs: list[MacAccountOnMac]


class MacAccountNodeStatus(BaseModel):
    """How a Mac handles accounts: when it last reported, and what stops it."""

    node_id: uuid.UUID
    node_name: str
    reported_at: datetime | None
    problem: str | None


class MacAccountOverviewResponse(BaseModel):
    accounts: list[MacAccountResponse]
    macs: list[MacAccountNodeStatus]
