"""Business rules for people's own accounts on the Macs themselves: ssh to macOS, with the GPU and everything.

Who may log in is the permission mac_accounts.use, from a role or given to one person (admins set it, or
approve a request for it). Each person gets one macOS account, the same username on every Mac, taken from
their email. The node-agent on each Mac asks every 30 seconds which accounts there should be, and creates,
locks or deletes accounts until the Mac matches:

- with the permission (and not disabled): the account exists and works;
- without it: the account is locked on every Mac and its programs are stopped; its files stay for
  DAYS_BEFORE_FILES_ARE_DELETED days (or until someone with mac_accounts.manage deletes them sooner);
- after that: the account and its files are deleted. The username stays the person's, for if they come back.

ssh keys are not copied to the Macs: sshd asks the backend at each login (build_authorized_keys), so the
person's portal SSH keys work at once, and a person who loses access is refused at their next login.

Other modules call this service. They never use this module's repository or models directly.
This module depends on the users, ssh keys, nodes and audit logs services.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta

from app.core.errors import ConflictError, NotFoundError
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.mac_accounts.models import MacAccessRequest, MacAccount, MacAccountNodeReport, MacAccountOnNode
from app.modules.mac_accounts.repository import MacAccountRepository
from app.modules.mac_accounts.schemas import (
    DAYS_BEFORE_FILES_ARE_DELETED,
    MacAccessRequestCreateRequest,
    MacAccessRequestResponse,
    MacAccessRequestStatus,
    MacAccountNodeStatus,
    MacAccountOnMac,
    MacAccountOverviewResponse,
    MacAccountResponse,
    MacAccountStatus,
    MacAccountSyncRequest,
    MacAccountSyncResponse,
    MacForShell,
    MyMacAccessResponse,
    PlannedAccountState,
    PlannedMacAccount,
    ReportedAccountState,
)
from app.modules.nodes.schemas import NodeResponse, NodeStatus
from app.modules.nodes.service import NodeService
from app.modules.roles.schemas import PermissionKey
from app.modules.ssh_keys.service import SshKeyService
from app.modules.users.schemas import AuthenticatedUser, UserResponse, UserStatus
from app.modules.users.service import UserService

MAXIMUM_USERNAME_LENGTH = 20
# Names macOS or Trinity use themselves, never given to a person.
RESERVED_USERNAMES = {
    "admin",
    "administrator",
    "daemon",
    "guest",
    "nobody",
    "root",
    "shared",
    "support",
    "system",
    "trinity",
    "trinity-jump",
}


def username_from_email(email: str) -> str:
    """The part before the @, as a macOS short name: "Amogh.Ramagiri@kyndryl.com" → "amogh.ramagiri"."""
    username = re.sub(r"[^a-z0-9._-]", "", email.split("@", 1)[0].lower())
    # No runs of dots or dashes, and none at either end.
    username = re.sub(r"[._-]{2,}", lambda match: match.group(0)[0], username).strip("._-")
    if not username[:1].isalpha():
        username = f"user{username}"
    return username[:MAXIMUM_USERNAME_LENGTH].rstrip("._-")


class MacAccountService:
    def __init__(
        self,
        mac_account_repository: MacAccountRepository,
        user_service: UserService,
        ssh_key_service: SshKeyService,
        node_service: NodeService,
        audit_log_service: AuditLogService,
    ) -> None:
        self.mac_account_repository = mac_account_repository
        self.user_service = user_service
        self.ssh_key_service = ssh_key_service
        self.node_service = node_service
        self.audit_log_service = audit_log_service

    # ── The person's own page ────────────────────────────────────────────────

    async def get_my_access(self, current_user: AuthenticatedUser) -> MyMacAccessResponse:
        has_access = current_user.has_permission(PermissionKey.MAC_ACCOUNTS_USE)
        account = await self.mac_account_repository.get_account_of_user(current_user.id)
        if account is not None:
            await self._follow_access(account, has_access, datetime.now(UTC))
        elif has_access:
            account = await self._create_account(await self.user_service.get_user(current_user.id))
        latest_request = await self.mac_account_repository.get_latest_request_of_user(current_user.id)

        macs: list[MacForShell] = []
        if has_access and account is not None:
            on_nodes = {
                account_on_node.node_id: account_on_node
                for account_on_node in await self.mac_account_repository.list_accounts_of_user_on_nodes(account.id)
            }
            for node in await self.node_service.list_nodes():
                account_on_node = on_nodes.get(node.id)
                macs.append(
                    MacForShell(
                        id=node.id,
                        name=node.name,
                        address=node.public_address,
                        is_online=node.status != NodeStatus.OFFLINE,
                        total_memory_in_gigabytes=node.total_memory_in_gigabytes,
                        free_memory_in_gigabytes=node.free_memory_in_gigabytes,
                        account_state=ReportedAccountState(account_on_node.state) if account_on_node else None,
                        problem=account_on_node.problem if account_on_node else None,
                    )
                )
        return MyMacAccessResponse(
            has_access=has_access,
            username=account.username if account else None,
            account_status=self._status_of(account, datetime.now(UTC)) if account else None,
            files_deleted_after=account.files_deleted_after if account else None,
            macs=macs,
            latest_request=(
                self._request_to_response(latest_request, await self.user_service.get_user(current_user.id))
                if latest_request
                else None
            ),
        )

    # ── Requests for access ──────────────────────────────────────────────────

    async def submit_request(
        self, current_user: AuthenticatedUser, request: MacAccessRequestCreateRequest
    ) -> MacAccessRequestResponse:
        if current_user.has_permission(PermissionKey.MAC_ACCOUNTS_USE):
            raise ConflictError("You already have access to the Macs.")
        if await self.mac_account_repository.get_pending_request_of_user(current_user.id) is not None:
            raise ConflictError("You already asked; your request is waiting for a decision.")
        access_request = await self.mac_account_repository.add_request(
            MacAccessRequest(user_id=current_user.id, reason=request.reason)
        )
        await self.audit_log_service.record(
            current_user, AuditAction.MAC_ACCESS_REQUEST_SUBMITTED, access_request.id, current_user.email
        )
        return self._request_to_response(access_request, await self.user_service.get_user(current_user.id))

    async def list_requests(self) -> list[MacAccessRequestResponse]:
        users = {user.id: user for user in await self.user_service.list_users()}
        return [
            self._request_to_response(access_request, users[access_request.user_id])
            for access_request in await self.mac_account_repository.list_requests()
        ]

    async def approve_request(self, request_id: uuid.UUID, reviewer: AuthenticatedUser) -> MacAccessRequestResponse:
        """Gives the person mac_accounts.use. Their account appears on every Mac within a minute."""
        access_request = await self._get_pending_request_or_raise(request_id)
        user = await self.user_service.get_user(access_request.user_id)
        await self.user_service.grant_permission(user.id, PermissionKey.MAC_ACCOUNTS_USE, reviewer)
        self._mark_reviewed(access_request, MacAccessRequestStatus.APPROVED, reviewer)
        await self.mac_account_repository.save_request(access_request)
        await self.audit_log_service.record(reviewer, AuditAction.MAC_ACCESS_REQUEST_APPROVED, access_request.id, user.email)
        return self._request_to_response(access_request, user)

    async def reject_request(self, request_id: uuid.UUID, reviewer: AuthenticatedUser) -> MacAccessRequestResponse:
        access_request = await self._get_pending_request_or_raise(request_id)
        user = await self.user_service.get_user(access_request.user_id)
        self._mark_reviewed(access_request, MacAccessRequestStatus.REJECTED, reviewer)
        await self.mac_account_repository.save_request(access_request)
        await self.audit_log_service.record(reviewer, AuditAction.MAC_ACCESS_REQUEST_REJECTED, access_request.id, user.email)
        return self._request_to_response(access_request, user)

    # ── For people with mac_accounts.manage ──────────────────────────────────

    async def get_overview(self) -> MacAccountOverviewResponse:
        """Every account, how it stands on each Mac, and how each Mac handles accounts."""
        accounts = await self._bring_accounts_up_to_date()
        users = {user.id: user for user in await self.user_service.list_users()}
        nodes = {node.id: node for node in await self.node_service.list_nodes()}
        on_nodes_by_account: dict[uuid.UUID, list[MacAccountOnNode]] = {}
        for account_on_node in await self.mac_account_repository.list_accounts_on_nodes():
            on_nodes_by_account.setdefault(account_on_node.mac_account_id, []).append(account_on_node)
        node_reports = {report.node_id: report for report in await self.mac_account_repository.list_node_reports()}
        now = datetime.now(UTC)
        return MacAccountOverviewResponse(
            accounts=[
                self._account_to_response(account, users[account.user_id], on_nodes_by_account.get(account.id, []), nodes, now)
                for account in accounts
            ],
            macs=[
                MacAccountNodeStatus(
                    node_id=node.id,
                    node_name=node.name,
                    reported_at=node_reports[node.id].reported_at if node.id in node_reports else None,
                    problem=node_reports[node.id].problem if node.id in node_reports else None,
                )
                for node in nodes.values()
            ],
        )

    async def take_away_access(self, mac_account_id: uuid.UUID, acting_user: AuthenticatedUser) -> None:
        """Takes mac_accounts.use from the person (a "deny" when their role gives it). Their next ssh login is
        refused at once; within a minute the account is locked on every Mac and its programs stopped."""
        account = await self._get_account_or_raise(mac_account_id)
        user = await self.user_service.get_user(account.user_id)
        await self.user_service.take_away_permission(user.id, PermissionKey.MAC_ACCOUNTS_USE, acting_user)
        await self._follow_access(account, has_access=False, now=datetime.now(UTC))
        await self.audit_log_service.record(
            acting_user, AuditAction.MAC_ACCOUNT_ACCESS_TAKEN_AWAY, account.id, user.email, {"username": account.username}
        )

    async def delete_files_now(self, mac_account_id: uuid.UUID, acting_user: AuthenticatedUser) -> None:
        """A locked account is deleted with its files on every Mac now, instead of after 30 days."""
        account = await self._get_account_or_raise(mac_account_id)
        now = datetime.now(UTC)
        await self._follow_access(
            account,
            has_access=account.user_id in await self.user_service.list_active_user_ids_with_permission(
                PermissionKey.MAC_ACCOUNTS_USE
            ),
            now=now,
        )
        if account.access_ended_at is None:
            raise ConflictError("This person still has access. Take their access away first.")
        if account.files_deleted_after is not None and account.files_deleted_after <= now:
            return
        account.files_deleted_after = now
        await self.mac_account_repository.save_account(account)
        user = await self.user_service.get_user(account.user_id)
        await self.audit_log_service.record(
            acting_user, AuditAction.MAC_ACCOUNT_FILES_DELETION_REQUESTED, account.id, user.email,
            {"username": account.username},
        )

    # ── For the node-agents ──────────────────────────────────────────────────

    async def sync_node(
        self, node_id: uuid.UUID, agent_token: str | None, report: MacAccountSyncRequest
    ) -> MacAccountSyncResponse:
        """A Mac reports its Trinity accounts and gets back what they should be."""
        await self.node_service.authenticate_agent(node_id, agent_token)
        accounts = await self._bring_accounts_up_to_date()
        accounts_by_username = {account.username: account for account in accounts}
        now = datetime.now(UTC)

        await self.mac_account_repository.replace_accounts_on_node(
            node_id,
            [
                MacAccountOnNode(
                    mac_account_id=accounts_by_username[reported.username].id,
                    node_id=node_id,
                    state=reported.state.value,
                    memory_in_megabytes=reported.memory_in_megabytes,
                    disk_in_megabytes=reported.disk_in_megabytes,
                    problem=reported.problem,
                    reported_at=now,
                )
                # Accounts Trinity does not know (made by hand) are not Trinity's to report on.
                for reported in {reported.username: reported for reported in report.accounts}.values()
                if reported.username in accounts_by_username
            ],
        )
        await self.mac_account_repository.save_node_report(
            MacAccountNodeReport(node_id=node_id, problem=report.problem, reported_at=now)
        )

        users = {user.id: user for user in await self.user_service.list_users()}
        return MacAccountSyncResponse(
            accounts=[
                PlannedMacAccount(
                    username=account.username,
                    full_name=users[account.user_id].full_name,
                    state=PlannedAccountState(self._status_of(account, now).value),
                )
                for account in accounts
            ]
        )

    async def build_authorized_keys(self, node_id: uuid.UUID, agent_token: str | None, username: str) -> str:
        """The authorized_keys file for one account on one Mac, asked for by that Mac's sshd at each login.

        Checked live: the person must not be disabled and must have mac_accounts.use right now. Then every
        SSH key they added in the portal may log in. Nothing for anyone else, so their login is refused.
        """
        await self.node_service.authenticate_agent(node_id, agent_token)
        account = await self.mac_account_repository.get_account_by_username(username)
        if account is None:
            return ""
        user = await self.user_service.get_user(account.user_id)
        if user.status == UserStatus.DISABLED:
            return ""
        permissions = await self.user_service.get_effective_permissions(user.id)
        if PermissionKey.MAC_ACCOUNTS_USE not in permissions.effective_permission_keys:
            return ""
        public_keys = await self.ssh_key_service.get_public_keys_of_user(user.id)
        return "".join(public_key + "\n" for public_key in public_keys)

    # ── Rules shared by the methods above ────────────────────────────────────

    async def _bring_accounts_up_to_date(self) -> list[MacAccount]:
        """Gives everyone with access an account, and marks who gained or lost access since last time."""
        holders = await self.user_service.list_active_user_ids_with_permission(PermissionKey.MAC_ACCOUNTS_USE)
        accounts = await self.mac_account_repository.list_accounts()
        now = datetime.now(UTC)
        for account in accounts:
            await self._follow_access(account, account.user_id in holders, now)
        for user_id in sorted(holders - {account.user_id for account in accounts}):
            await self._create_account(await self.user_service.get_user(user_id))
        return await self.mac_account_repository.list_accounts()

    async def _create_account(self, user: UserResponse) -> MacAccount | None:
        """None when another request made it at the same moment; the next one sees it."""
        taken_usernames = (
            {account.username for account in await self.mac_account_repository.list_accounts()}
            | await self.node_service.list_own_usernames_of_macs()
            | RESERVED_USERNAMES
        )
        username = self._choose_username(user.email, taken_usernames)
        account = MacAccount(user_id=user.id, username=username)
        if not await self.mac_account_repository.add_account(account):
            return await self.mac_account_repository.get_account_of_user(user.id)
        # No actor: Trinity made it because the person has the permission.
        await self.audit_log_service.record(None, AuditAction.MAC_ACCOUNT_CREATED, account.id, user.email, {"username": username})
        return account

    @staticmethod
    def _choose_username(email: str, taken_usernames: set[str]) -> str:
        """From the email; with a number after it when that name is taken: "amogh", "amogh2", "amogh3"."""
        base_username = username_from_email(email)
        if base_username not in taken_usernames:
            return base_username
        number = 2
        while True:
            suffix = str(number)
            username = base_username[: MAXIMUM_USERNAME_LENGTH - len(suffix)].rstrip("._-") + suffix
            if username not in taken_usernames:
                return username
            number += 1

    async def _follow_access(self, account: MacAccount, has_access: bool, now: datetime) -> None:
        if has_access and account.access_ended_at is not None:
            # Back again: the same account, unlocked (or created again, if its files were already deleted).
            account.access_ended_at = None
            account.files_deleted_after = None
            await self.mac_account_repository.save_account(account)
        elif not has_access and account.access_ended_at is None:
            account.access_ended_at = now
            account.files_deleted_after = now + timedelta(days=DAYS_BEFORE_FILES_ARE_DELETED)
            await self.mac_account_repository.save_account(account)

    @staticmethod
    def _status_of(account: MacAccount, now: datetime) -> MacAccountStatus:
        if account.access_ended_at is None:
            return MacAccountStatus.ACTIVE
        if account.files_deleted_after is not None and account.files_deleted_after <= now:
            return MacAccountStatus.DELETED
        return MacAccountStatus.LOCKED

    def _account_to_response(
        self,
        account: MacAccount,
        user: UserResponse,
        accounts_on_nodes: list[MacAccountOnNode],
        nodes: dict[uuid.UUID, NodeResponse],
        now: datetime,
    ) -> MacAccountResponse:
        return MacAccountResponse(
            id=account.id,
            user_id=account.user_id,
            full_name=user.full_name,
            email=user.email,
            username=account.username,
            status=self._status_of(account, now),
            access_ended_at=account.access_ended_at,
            files_deleted_after=account.files_deleted_after,
            created_at=account.created_at,
            on_macs=[
                MacAccountOnMac(
                    node_id=account_on_node.node_id,
                    node_name=nodes[account_on_node.node_id].name,
                    state=ReportedAccountState(account_on_node.state),
                    memory_in_megabytes=account_on_node.memory_in_megabytes,
                    disk_in_megabytes=account_on_node.disk_in_megabytes,
                    problem=account_on_node.problem,
                    reported_at=account_on_node.reported_at,
                )
                for account_on_node in accounts_on_nodes
                if account_on_node.node_id in nodes
            ],
        )

    @staticmethod
    def _request_to_response(access_request: MacAccessRequest, user: UserResponse) -> MacAccessRequestResponse:
        return MacAccessRequestResponse(
            id=access_request.id,
            user_id=access_request.user_id,
            full_name=user.full_name,
            email=user.email,
            reason=access_request.reason,
            status=MacAccessRequestStatus(access_request.status),
            reviewed_by_user_id=access_request.reviewed_by_user_id,
            reviewed_at=access_request.reviewed_at,
            created_at=access_request.created_at,
        )

    @staticmethod
    def _mark_reviewed(
        access_request: MacAccessRequest, status: MacAccessRequestStatus, reviewer: AuthenticatedUser
    ) -> None:
        access_request.status = status.value
        access_request.reviewed_by_user_id = reviewer.id
        access_request.reviewed_at = datetime.now(UTC)

    async def _get_pending_request_or_raise(self, request_id: uuid.UUID) -> MacAccessRequest:
        access_request = await self.mac_account_repository.get_request(request_id)
        if access_request is None:
            raise NotFoundError("Request not found.")
        if access_request.status != MacAccessRequestStatus.PENDING:
            raise ConflictError(f"This request was already {access_request.status}.")
        return access_request

    async def _get_account_or_raise(self, mac_account_id: uuid.UUID) -> MacAccount:
        account = await self.mac_account_repository.get_account(mac_account_id)
        if account is None:
            raise NotFoundError("Account not found.")
        return account
