"""Database queries for SSH public keys. Only SshKeyService uses this repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.modules.ssh_keys.models import SshKey


class SshKeyRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def list_keys_of_user(self, user_id: uuid.UUID) -> list[SshKey]:
        result = await self.database_session.scalars(
            select(SshKey).where(SshKey.user_id == user_id).order_by(SshKey.created_at)
        )
        return list(result)

    async def count_keys_of_user(self, user_id: uuid.UUID) -> int:
        return await self.database_session.scalar(
            select(func.count()).select_from(SshKey).where(SshKey.user_id == user_id)
        )

    async def list_keys_by_ids(self, key_ids: list[uuid.UUID]) -> list[SshKey]:
        if not key_ids:
            return []
        result = await self.database_session.scalars(
            select(SshKey).where(SshKey.id.in_(key_ids)).order_by(SshKey.created_at)
        )
        return list(result)

    async def get_key_of_user(self, user_id: uuid.UUID, key_id: uuid.UUID) -> SshKey | None:
        return await self.database_session.scalar(
            select(SshKey).where(SshKey.id == key_id, SshKey.user_id == user_id)
        )

    async def add_key(self, ssh_key: SshKey) -> SshKey:
        self.database_session.add(ssh_key)
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError("You have already added this key.") from error
        return ssh_key

    async def delete_key(self, ssh_key: SshKey) -> None:
        await self.database_session.delete(ssh_key)
        await self.database_session.flush()
