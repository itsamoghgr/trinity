"""Database queries for users, quota overrides and permission overrides. Only UserService uses this repository."""

import uuid

from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.modules.users.models import User, UserPermissionOverride, UserQuotaOverride, UserStatus


class UserRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.database_session.get(User, user_id)

    async def get_user_by_email(self, email: str) -> User | None:
        return await self.database_session.scalar(select(User).where(User.email == email))

    async def list_users(self) -> list[User]:
        result = await self.database_session.scalars(select(User).order_by(User.full_name))
        return list(result)

    async def count_users_with_role(self, role_id: uuid.UUID) -> int:
        return await self.database_session.scalar(
            select(func.count()).select_from(User).where(User.role_id == role_id)
        )

    async def count_enabled_users_with_role(self, role_id: uuid.UUID) -> int:
        return await self.database_session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role_id == role_id, User.status != UserStatus.DISABLED.value)
        )

    async def lock_first_admin_creation(self) -> None:
        """Until the transaction ends, nobody else can create the first admin at the same moment."""
        await self.database_session.execute(text("SELECT pg_advisory_xact_lock(hashtext('trinity.first_admin'))"))

    async def add_user(self, user: User) -> User:
        self.database_session.add(user)
        await self._save_changes(conflict_message=f"A user with the email {user.email} already exists.")
        return user

    async def save_user(self, user: User) -> User:
        await self._save_changes(conflict_message="Could not save the user.")
        return user

    async def get_quota_override(self, user_id: uuid.UUID) -> UserQuotaOverride | None:
        return await self.database_session.get(UserQuotaOverride, user_id)

    async def save_quota_override(self, quota_override: UserQuotaOverride) -> UserQuotaOverride:
        self.database_session.add(quota_override)
        await self._save_changes(conflict_message="Could not save the quota.")
        return quota_override

    async def list_permission_overrides(self, user_id: uuid.UUID) -> list[UserPermissionOverride]:
        result = await self.database_session.scalars(
            select(UserPermissionOverride)
            .where(UserPermissionOverride.user_id == user_id)
            .order_by(UserPermissionOverride.permission_key)
        )
        return list(result)

    async def replace_permission_overrides(
        self, user_id: uuid.UUID, overrides: list[UserPermissionOverride]
    ) -> list[UserPermissionOverride]:
        await self.database_session.execute(
            delete(UserPermissionOverride).where(UserPermissionOverride.user_id == user_id)
        )
        self.database_session.add_all(overrides)
        await self._save_changes(conflict_message="Could not save the permission overrides.")
        return await self.list_permission_overrides(user_id)

    async def _save_changes(self, conflict_message: str) -> None:
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError(conflict_message) from error
