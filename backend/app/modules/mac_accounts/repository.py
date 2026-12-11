"""Database queries for accounts on the Macs and requests for them. Only MacAccountService uses this repository."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.modules.mac_accounts.models import MacAccessRequest, MacAccount, MacAccountNodeReport, MacAccountOnNode
from app.modules.mac_accounts.schemas import MacAccessRequestStatus


class MacAccountRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    # ── Accounts ─────────────────────────────────────────────────────────────

    async def list_accounts(self) -> list[MacAccount]:
        return list(await self.database_session.scalars(select(MacAccount).order_by(MacAccount.username)))

    async def get_account(self, mac_account_id: uuid.UUID) -> MacAccount | None:
        return await self.database_session.get(MacAccount, mac_account_id)

    async def get_account_of_user(self, user_id: uuid.UUID) -> MacAccount | None:
        return await self.database_session.scalar(select(MacAccount).where(MacAccount.user_id == user_id))

    async def get_account_by_username(self, username: str) -> MacAccount | None:
        return await self.database_session.scalar(select(MacAccount).where(MacAccount.username == username))

    async def add_account(self, mac_account: MacAccount) -> bool:
        """False when the person already got one, or the username was taken, at the same moment (another Mac
        reporting): the caller reads the accounts again."""
        try:
            async with self.database_session.begin_nested():
                self.database_session.add(mac_account)
        except IntegrityError:
            return False
        return True

    async def save_account(self, mac_account: MacAccount) -> MacAccount:
        await self.database_session.flush()
        return mac_account

    # ── What the Macs reported ───────────────────────────────────────────────

    async def list_accounts_on_nodes(self) -> list[MacAccountOnNode]:
        return list(await self.database_session.scalars(select(MacAccountOnNode)))

    async def list_accounts_of_user_on_nodes(self, mac_account_id: uuid.UUID) -> list[MacAccountOnNode]:
        return list(
            await self.database_session.scalars(
                select(MacAccountOnNode).where(MacAccountOnNode.mac_account_id == mac_account_id)
            )
        )

    async def replace_accounts_on_node(self, node_id: uuid.UUID, accounts_on_node: list[MacAccountOnNode]) -> None:
        await self.database_session.execute(delete(MacAccountOnNode).where(MacAccountOnNode.node_id == node_id))
        self.database_session.add_all(accounts_on_node)
        await self.database_session.flush()

    async def list_node_reports(self) -> list[MacAccountNodeReport]:
        return list(await self.database_session.scalars(select(MacAccountNodeReport)))

    async def save_node_report(self, node_report: MacAccountNodeReport) -> None:
        await self.database_session.merge(node_report)
        await self.database_session.flush()

    # ── Requests ─────────────────────────────────────────────────────────────

    async def list_requests(self) -> list[MacAccessRequest]:
        return list(
            await self.database_session.scalars(select(MacAccessRequest).order_by(MacAccessRequest.created_at.desc()))
        )

    async def get_request(self, request_id: uuid.UUID) -> MacAccessRequest | None:
        return await self.database_session.get(MacAccessRequest, request_id)

    async def get_latest_request_of_user(self, user_id: uuid.UUID) -> MacAccessRequest | None:
        return await self.database_session.scalar(
            select(MacAccessRequest)
            .where(MacAccessRequest.user_id == user_id)
            .order_by(MacAccessRequest.created_at.desc())
            .limit(1)
        )

    async def get_pending_request_of_user(self, user_id: uuid.UUID) -> MacAccessRequest | None:
        return await self.database_session.scalar(
            select(MacAccessRequest).where(
                MacAccessRequest.user_id == user_id,
                MacAccessRequest.status == MacAccessRequestStatus.PENDING.value,
            )
        )

    async def add_request(self, request: MacAccessRequest) -> MacAccessRequest:
        # A savepoint, so a duplicate (two clicks at the same moment) does not spoil the whole transaction.
        try:
            async with self.database_session.begin_nested():
                self.database_session.add(request)
        except IntegrityError as error:
            raise ConflictError("You already asked; your request is waiting for a decision.") from error
        return request

    async def save_request(self, request: MacAccessRequest) -> MacAccessRequest:
        await self.database_session.flush()
        return request
