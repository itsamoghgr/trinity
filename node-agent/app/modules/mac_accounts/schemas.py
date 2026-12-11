"""What the node-agent reports about people's accounts on this Mac (PUT /api/mac-accounts/sync) and the plan
it gets back. Matches backend/app/modules/mac_accounts/schemas.py."""

from enum import StrEnum

from pydantic import BaseModel


class PlannedAccountState(StrEnum):
    ACTIVE = "active"
    LOCKED = "locked"
    DELETED = "deleted"


class AccountState(StrEnum):
    """How an account stands on this Mac."""

    ACTIVE = "active"
    LOCKED = "locked"


class ReportedState(StrEnum):
    ACTIVE = "active"
    LOCKED = "locked"
    # Not on this Mac, because creating it failed (the problem says why).
    MISSING = "missing"


class MacAccountReport(BaseModel):
    username: str
    state: ReportedState
    memory_in_megabytes: int = 0
    disk_in_megabytes: int | None = None
    problem: str | None = None


class MacAccountSyncRequest(BaseModel):
    accounts: list[MacAccountReport]
    # Something that stops this Mac handling accounts at all, for example setup-mac.sh not run yet.
    problem: str | None = None


class PlannedMacAccount(BaseModel):
    username: str
    full_name: str
    state: PlannedAccountState


class MacAccountSyncResponse(BaseModel):
    accounts: list[PlannedMacAccount]


class AccountOnThisMac(BaseModel):
    """One Trinity account as macOS has it."""

    username: str
    user_id: int
    state: AccountState
