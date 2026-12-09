"""Database queries for roles and permissions. Only RoleService uses this repository."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.modules.roles.models import Permission, Role, RolePermission


class RoleRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def list_permissions(self) -> list[Permission]:
        result = await self.database_session.scalars(select(Permission).order_by(Permission.key))
        return list(result)

    async def list_roles(self) -> list[Role]:
        result = await self.database_session.scalars(select(Role).order_by(Role.name))
        return list(result)

    async def get_role_by_id(self, role_id: uuid.UUID) -> Role | None:
        return await self.database_session.get(Role, role_id)

    async def get_role_by_name(self, name: str) -> Role | None:
        return await self.database_session.scalar(select(Role).where(Role.name == name))

    async def add_role(self, role: Role) -> Role:
        self.database_session.add(role)
        await self._save_changes(conflict_message=f"A role named '{role.name}' already exists.")
        return role

    async def save_role(self, role: Role) -> Role:
        await self._save_changes(conflict_message=f"A role named '{role.name}' already exists.")
        return role

    async def replace_role_permissions(self, role: Role, permission_keys: set[str]) -> Role:
        role.permission_links = [
            RolePermission(permission_key=permission_key) for permission_key in sorted(permission_keys)
        ]
        await self._save_changes(conflict_message="Could not save the role's permissions.")
        return role

    async def delete_role(self, role: Role) -> None:
        await self.database_session.delete(role)
        # users.role_id refuses the delete while any user still has this role.
        await self._save_changes(
            conflict_message=f"The role '{role.name}' is still assigned to users. Move them to another role first."
        )

    async def _save_changes(self, conflict_message: str) -> None:
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError(conflict_message) from error
