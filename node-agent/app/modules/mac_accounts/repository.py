"""People's accounts on this Mac: macOS's user records, through the helper setup-mac.sh installs, and the
backend's plan. Only MacAccountService uses this repository.

Creating, locking and deleting macOS accounts needs root. The node-agent runs as the Mac's own user, so
setup-mac.sh installs a small root-owned helper (/usr/local/libexec/trinity-mac-accounts) and lets this user
run that one program with sudo, nothing else. The helper only touches accounts in the trinity-mac-users group
with user ids 2000-2999, so the Mac's own users are out of its reach whatever it is asked.
"""

import asyncio
import subprocess

import httpx

from app.core.configuration import Settings
from app.modules.mac_accounts.schemas import (
    AccountOnThisMac,
    AccountState,
    MacAccountSyncRequest,
    MacAccountSyncResponse,
)

BACKEND_REQUEST_TIMEOUT_IN_SECONDS = 20
# Creating an account can take macOS a while (it makes the home folder); deleting a big home folder longer.
HELPER_TIMEOUT_IN_SECONDS = 10 * 60
KILOBYTES_PER_MEGABYTE = 1024


class MacAccountCommandError(Exception):
    """The helper refused or failed; the message says why, in plain words."""


class MacAccountRepository:
    def __init__(self, settings: Settings) -> None:
        self.backend_url = settings.backend_url.rstrip("/")
        self.node_id = settings.node_id
        self.agent_token = settings.agent_token
        self.helper_command = settings.mac_accounts_command

    # ── The backend ─────────────────────────────────────────────────────────

    async def sync(self, report: MacAccountSyncRequest) -> MacAccountSyncResponse:
        async with httpx.AsyncClient(timeout=BACKEND_REQUEST_TIMEOUT_IN_SECONDS) as client:
            response = await client.put(
                f"{self.backend_url}/api/mac-accounts/sync",
                params={"node_id": self.node_id},
                json=report.model_dump(mode="json"),
                headers={"Authorization": f"Bearer {self.agent_token}"},
            )
            response.raise_for_status()
            return MacAccountSyncResponse.model_validate(response.json())

    # ── macOS, through the helper ───────────────────────────────────────────

    async def list_accounts(self) -> list[AccountOnThisMac]:
        """Every Trinity account on this Mac: one "username user_id active|locked" line each."""
        accounts = []
        for line in (await self._run_helper("list")).splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[1].isdigit() and parts[2] in {state.value for state in AccountState}:
                accounts.append(AccountOnThisMac(username=parts[0], user_id=int(parts[1]), state=AccountState(parts[2])))
        return accounts

    async def create_account(self, username: str, full_name: str) -> None:
        await self._run_helper("create", username, full_name)

    async def unlock_account(self, username: str) -> None:
        await self._run_helper("unlock", username)

    async def lock_account(self, username: str) -> None:
        """Also stops every program the account runs, its ssh sessions included."""
        await self._run_helper("lock", username)

    async def delete_account(self, username: str) -> None:
        """The account and its home folder, with every file in it."""
        await self._run_helper("delete", username)

    async def measure_home_folder_in_megabytes(self, username: str) -> int | None:
        output = (await self._run_helper("disk-usage", username)).strip()
        return int(output) if output.isdigit() else None

    async def _run_helper(self, *arguments: str) -> str:
        try:
            process = await asyncio.create_subprocess_exec(
                *self.helper_command,
                *arguments,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as error:
            raise MacAccountCommandError(f"Cannot run {self.helper_command[0]}: {error}") from error
        try:
            output, errors = await asyncio.wait_for(process.communicate(), HELPER_TIMEOUT_IN_SECONDS)
        except TimeoutError as error:
            process.kill()
            raise MacAccountCommandError(f"{arguments[0]} took longer than {HELPER_TIMEOUT_IN_SECONDS} seconds.") from error
        if process.returncode != 0:
            message = errors.decode(errors="replace").strip() or output.decode(errors="replace").strip()
            raise MacAccountCommandError(message or f"{arguments[0]} failed (exit code {process.returncode}).")
        return output.decode(errors="replace")

    # ── Memory ──────────────────────────────────────────────────────────────

    @staticmethod
    def read_memory_in_megabytes_by_user_id() -> dict[int, int]:
        """What each user's programs take now (resident memory), summed. ps shows every process without root."""
        try:
            result = subprocess.run(["ps", "-axo", "uid=,rss="], capture_output=True, text=True, timeout=10, check=True)
        except (FileNotFoundError, subprocess.SubprocessError):
            return {}
        kilobytes_by_user_id: dict[int, int] = {}
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                user_id = int(parts[0])
                kilobytes_by_user_id[user_id] = kilobytes_by_user_id.get(user_id, 0) + int(parts[1])
        return {user_id: kilobytes // KILOBYTES_PER_MEGABYTE for user_id, kilobytes in kilobytes_by_user_id.items()}
