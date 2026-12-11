"""Keeps people's own accounts on this Mac in step with the portal.

Every 30 seconds the node-agent reports the Trinity accounts on this Mac (locked or not, memory, disk, and
what went wrong) and gets back every account Trinity made, each to be active, locked or deleted. Then it
creates, unlocks, locks or deletes accounts until the Mac matches:

- active: the account exists and works. Logging in uses the person's portal SSH keys, which sshd asks the
  backend for at each login (setup-mac.sh sets that up), so keys are never copied here;
- locked: the person lost access. Their programs are stopped, ssh refuses them, their files stay;
- deleted: the account and its home folder are deleted.

A Trinity account the portal does not list (for example after the backend's database was replaced) is
locked, never deleted: deleting someone's files needs the portal to say so.
"""

import asyncio
import time

import httpx

from app.core.logging import get_logger
from app.modules.mac_accounts.repository import MacAccountCommandError, MacAccountRepository
from app.modules.mac_accounts.schemas import (
    AccountOnThisMac,
    AccountState,
    MacAccountReport,
    MacAccountSyncRequest,
    PlannedAccountState,
    PlannedMacAccount,
    ReportedState,
)

logger = get_logger(__name__)

# Measuring a home folder reads every file in it, so it is done now and then, not every 30 seconds.
SECONDS_BETWEEN_DISK_MEASUREMENTS = 30 * 60
SETUP_MISSING_PROBLEM = (
    "Accounts are not set up on this Mac yet: run setup/setup-mac.sh node on it again. ({detail})"
)


class MacAccountService:
    def __init__(self, repository: MacAccountRepository, interval_in_seconds: int) -> None:
        self.repository = repository
        self.interval_in_seconds = interval_in_seconds
        # What went wrong with each account the last time, until it works.
        self.problems: dict[str, str] = {}
        # username: (when measured, megabytes)
        self.disk_measurements: dict[str, tuple[float, int | None]] = {}

    async def keep_accounts_in_step_forever(self) -> None:
        """Runs for as long as the node-agent does. Nothing that goes wrong here stops it."""
        was_failing = False
        while True:
            try:
                await self.follow_plan_once()
                was_failing = False
            except httpx.HTTPError as error:
                if not was_failing:
                    logger.warning("mac_accounts.backend_unreachable", error=str(error))
                was_failing = True
            except Exception:
                logger.exception("mac_accounts.check_failed")
            await asyncio.sleep(self.interval_in_seconds)

    async def follow_plan_once(self) -> None:
        report = await self.build_report()
        plan = await self.repository.sync(report)
        if report.problem is not None:
            return
        accounts_here = {account.username: account for account in await self.repository.list_accounts()}
        planned_usernames = {planned.username for planned in plan.accounts}
        for planned in plan.accounts:
            await self._follow(planned, accounts_here.get(planned.username))
        for username, account in accounts_here.items():
            if username not in planned_usernames and account.state == AccountState.ACTIVE:
                await self._act(username, "lock", self.repository.lock_account(username))
        for username in list(self.problems):
            if username not in planned_usernames and username not in accounts_here:
                del self.problems[username]

    async def build_report(self) -> MacAccountSyncRequest:
        try:
            accounts = await self.repository.list_accounts()
        except MacAccountCommandError as error:
            return MacAccountSyncRequest(accounts=[], problem=SETUP_MISSING_PROBLEM.format(detail=error))
        memory_by_user_id = await asyncio.to_thread(self.repository.read_memory_in_megabytes_by_user_id)
        reports = [
            MacAccountReport(
                username=account.username,
                state=ReportedState(account.state.value),
                memory_in_megabytes=memory_by_user_id.get(account.user_id, 0),
                disk_in_megabytes=await self._disk_use_of(account),
                problem=self.problems.get(account.username),
            )
            for account in accounts
        ]
        # Accounts that could not be created: not here, but the portal should say why.
        usernames_here = {account.username for account in accounts}
        reports += [
            MacAccountReport(username=username, state=ReportedState.MISSING, problem=problem)
            for username, problem in self.problems.items()
            if username not in usernames_here
        ]
        return MacAccountSyncRequest(accounts=reports)

    async def _follow(self, planned: PlannedMacAccount, account_here: AccountOnThisMac | None) -> None:
        username = planned.username
        if planned.state == PlannedAccountState.ACTIVE:
            if account_here is None:
                await self._act(username, "create", self.repository.create_account(username, planned.full_name))
            elif account_here.state == AccountState.LOCKED:
                await self._act(username, "unlock", self.repository.unlock_account(username))
            else:
                self.problems.pop(username, None)
        elif planned.state == PlannedAccountState.LOCKED:
            if account_here is not None and account_here.state == AccountState.ACTIVE:
                await self._act(username, "lock", self.repository.lock_account(username))
            else:
                self.problems.pop(username, None)
        elif account_here is not None:
            await self._act(username, "delete", self.repository.delete_account(username))
            self.disk_measurements.pop(username, None)
        else:
            self.problems.pop(username, None)

    async def _act(self, username: str, action: str, command) -> None:
        try:
            await command
        except MacAccountCommandError as error:
            if self.problems.get(username) != str(error):
                logger.warning("mac_accounts.action_failed", username=username, action=action, problem=str(error))
            self.problems[username] = f"Could not {action} the account: {error}"
        else:
            logger.info("mac_accounts.action_done", username=username, action=action)
            self.problems.pop(username, None)

    async def _disk_use_of(self, account: AccountOnThisMac) -> int | None:
        measured = self.disk_measurements.get(account.username)
        if measured is not None and time.monotonic() - measured[0] < SECONDS_BETWEEN_DISK_MEASUREMENTS:
            return measured[1]
        try:
            megabytes = await self.repository.measure_home_folder_in_megabytes(account.username)
        except MacAccountCommandError:
            megabytes = None
        self.disk_measurements[account.username] = (time.monotonic(), megabytes)
        return megabytes
