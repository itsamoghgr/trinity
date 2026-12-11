"""Database queries for API keys. Only ApiKeyService uses this repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.api_keys.models import ApiKey


class ApiKeyRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def list_keys_of_user(self, user_id: uuid.UUID) -> list[ApiKey]:
        return list(
            await self.database_session.scalars(
                select(ApiKey).where(ApiKey.user_id == user_id).order_by(ApiKey.created_at)
            )
        )

    async def list_all_keys(self) -> list[ApiKey]:
        return list(await self.database_session.scalars(select(ApiKey).order_by(ApiKey.created_at)))

    async def count_keys_of_user(self, user_id: uuid.UUID) -> int:
        return await self.database_session.scalar(select(func.count()).where(ApiKey.user_id == user_id)) or 0

    async def get_key(self, key_id: uuid.UUID) -> ApiKey | None:
        return await self.database_session.get(ApiKey, key_id)

    async def find_key_by_hash(self, key_hash: str) -> ApiKey | None:
        return await self.database_session.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))

    async def add_key(self, api_key: ApiKey) -> ApiKey:
        self.database_session.add(api_key)
        await self.database_session.flush()
        return api_key

    async def save_key(self, api_key: ApiKey) -> ApiKey:
        await self.database_session.flush()
        return api_key

    async def delete_key(self, api_key: ApiKey) -> None:
        await self.database_session.delete(api_key)
        await self.database_session.flush()
