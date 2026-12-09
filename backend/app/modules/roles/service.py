"""Business rules for roles and permissions.

Other modules call this service. They never use this module's repository or models directly.
This module knows nothing about users: the users module uses it, never the other way around.
Changes are recorded with AuditLogService, which depends on no other module.
"""

import uuid

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.modules.audit_logs.schemas import AuditAction, AuditActor
from app.modules.audit_logs.service import AuditLogService
from app.modules.roles.models import Role
from app.modules.roles.repository import RoleRepository
from app.modules.roles.schemas import (
    ADMIN_ROLE_NAME,
    PermissionKey,
    PermissionResponse,
    RoleCreateRequest,
    RoleResponse,
    RoleUpdateRequest,
)

ALL_PERMISSION_KEYS = frozenset(PermissionKey)


class RoleService:
    def __init__(self, role_repository: RoleRepository, audit_log_service: AuditLogService) -> None:
        self.role_repository = role_repository
        self.audit_log_service = audit_log_service

    async def list_permissions(self) -> list[PermissionResponse]:
        permissions = await self.role_repository.list_permissions()
        return [PermissionResponse.model_validate(permission) for permission in permissions]

    async def list_roles(self) -> list[RoleResponse]:
        roles = await self.role_repository.list_roles()
        return [self._to_response(role) for role in roles]

    async def get_role(self, role_id: uuid.UUID) -> RoleResponse:
        return self._to_response(await self._get_role_or_raise(role_id))

    async def get_role_by_name(self, name: str) -> RoleResponse:
        role = await self.role_repository.get_role_by_name(name)
        if role is None:
            raise NotFoundError(f"Role '{name}' not found.")
        return self._to_response(role)

    async def create_role(
        self, request: RoleCreateRequest, acting_user_permission_keys: frozenset[PermissionKey], actor: AuditActor
    ) -> RoleResponse:
        permission_keys = set(request.permission_keys)
        self._ensure_can_hand_out(permission_keys, acting_user_permission_keys)

        role = Role(
            name=request.name,
            description=request.description,
            is_system_role=False,
            has_no_limits=request.has_no_limits,
            default_maximum_instances=request.default_maximum_instances,
            default_maximum_cpu_cores=request.default_maximum_cpu_cores,
            default_maximum_memory_in_gigabytes=request.default_maximum_memory_in_gigabytes,
            default_maximum_disk_in_gigabytes=request.default_maximum_disk_in_gigabytes,
            instance_lifetime_in_days=request.instance_lifetime_in_days,
            deletion_grace_period_in_days=request.deletion_grace_period_in_days,
            permission_links=[],
        )
        role = await self.role_repository.add_role(role)
        role = await self.role_repository.replace_role_permissions(role, permission_keys)
        await self.audit_log_service.record(
            actor, AuditAction.ROLE_CREATED, role.id, role.name, {"permissions": sorted(permission_keys)}
        )
        return self._to_response(role)

    async def update_role(self, role_id: uuid.UUID, request: RoleUpdateRequest, actor: AuditActor) -> RoleResponse:
        role = await self._get_role_or_raise(role_id)
        changes = request.model_dump(exclude_unset=True)
        values_before = {field_name: getattr(role, field_name) for field_name in changes}

        if "name" in changes and changes["name"] != role.name and role.is_system_role:
            raise ConflictError(f"The built-in role '{role.name}' cannot be renamed.")

        # Only instance_lifetime_in_days may be set to empty (meaning "never expire").
        for field_name, value in changes.items():
            if value is None and field_name != "instance_lifetime_in_days":
                continue
            setattr(role, field_name, value)

        saved_role = await self.role_repository.save_role(role)
        values_after = {field_name: getattr(saved_role, field_name) for field_name in values_before}
        described_changes = self.audit_log_service.describe_changes(values_before, values_after)
        if described_changes:
            await self.audit_log_service.record(
                actor, AuditAction.ROLE_UPDATED, saved_role.id, saved_role.name, described_changes
            )
        return self._to_response(saved_role)

    async def replace_role_permissions(
        self,
        role_id: uuid.UUID,
        permission_keys: list[PermissionKey],
        acting_user_permission_keys: frozenset[PermissionKey],
        actor: AuditActor,
    ) -> RoleResponse:
        role = await self._get_role_or_raise(role_id)
        if role.name == ADMIN_ROLE_NAME:
            raise ConflictError("The admin role always has every permission and cannot be changed.")

        new_permission_keys = set(permission_keys)
        self._ensure_can_hand_out(new_permission_keys, acting_user_permission_keys)

        permission_keys_before = set(role.permission_keys)
        role = await self.role_repository.replace_role_permissions(role, new_permission_keys)
        if new_permission_keys != permission_keys_before:
            await self.audit_log_service.record(
                actor,
                AuditAction.ROLE_PERMISSIONS_CHANGED,
                role.id,
                role.name,
                {
                    "added": sorted(new_permission_keys - permission_keys_before),
                    "removed": sorted(permission_keys_before - new_permission_keys),
                },
            )
        return self._to_response(role)

    async def delete_role(self, role_id: uuid.UUID, actor: AuditActor) -> None:
        role = await self._get_role_or_raise(role_id)
        if role.is_system_role:
            raise ConflictError(f"The built-in role '{role.name}' cannot be deleted.")
        role_name = role.name
        await self.role_repository.delete_role(role)
        await self.audit_log_service.record(actor, AuditAction.ROLE_DELETED, role_id, role_name)

    @staticmethod
    def get_permission_keys_of_role(role: RoleResponse) -> frozenset[PermissionKey]:
        """The admin role has every permission, including ones added in future versions."""
        if role.name == ADMIN_ROLE_NAME:
            return ALL_PERMISSION_KEYS
        return frozenset(role.permission_keys)

    @staticmethod
    def _ensure_can_hand_out(
        permission_keys: set[PermissionKey], acting_user_permission_keys: frozenset[PermissionKey]
    ) -> None:
        """Nobody can give a role a permission they do not have themselves."""
        missing_permission_keys = permission_keys - acting_user_permission_keys
        if missing_permission_keys:
            raise PermissionDeniedError(
                "You can only hand out permissions you have yourself. Missing: "
                + ", ".join(sorted(missing_permission_keys))
            )

    async def _get_role_or_raise(self, role_id: uuid.UUID) -> Role:
        role = await self.role_repository.get_role_by_id(role_id)
        if role is None:
            raise NotFoundError("Role not found.")
        return role

    @staticmethod
    def _to_response(role: Role) -> RoleResponse:
        return RoleResponse.model_validate(role)
