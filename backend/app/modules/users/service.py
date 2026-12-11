"""Business rules for users: who is calling, what they may do, inviting, roles, disabling, quotas.

Other modules call this service. They never use this module's repository or models directly.
Uses RoleService, AuthService and AuditLogService; none of them uses this service, so there is no loop.
"""

import secrets
import uuid
from datetime import UTC, datetime

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.auth.schemas import AccessTokenClaims, GeneratedLink
from app.modules.auth.service import AuthService
from app.modules.roles.schemas import ADMIN_ROLE_NAME, PermissionKey, RoleResponse
from app.modules.roles.service import RoleService
from app.modules.users.models import (
    PermissionOverrideEffect,
    User,
    UserPermissionOverride,
    UserQuotaOverride,
    UserStatus,
)
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import (
    AuthenticatedUser,
    EffectivePermissionsResponse,
    FirstAdminCreateRequest,
    InviteLinkResponse,
    MyProfileResponse,
    MyProfileUpdateRequest,
    PermissionOverride,
    PermissionOverridesReplaceRequest,
    QuotaOverrideValues,
    QuotaValues,
    UserQuotaResponse,
    UserResponse,
)


class UserService:
    def __init__(
        self,
        user_repository: UserRepository,
        role_service: RoleService,
        auth_service: AuthService,
        audit_log_service: AuditLogService,
    ) -> None:
        self.user_repository = user_repository
        self.role_service = role_service
        self.auth_service = auth_service
        self.audit_log_service = audit_log_service

    # ── Who is calling ───────────────────────────────────────────────────────

    async def get_authenticated_user(self, token_claims: AccessTokenClaims) -> AuthenticatedUser:
        return await self.get_authenticated_user_by_id(token_claims.user_id)

    async def get_authenticated_user_by_id(self, user_id: uuid.UUID) -> AuthenticatedUser:
        """The person and what they may do, checked the same way for a portal login and an API key's owner."""
        user = await self.user_repository.get_user_by_id(user_id)
        if user is None:
            raise PermissionDeniedError("There is no Trinity account for this login.")
        if user.status == UserStatus.DISABLED:
            raise PermissionDeniedError("Your account is disabled. Contact an admin.")
        if user.status == UserStatus.INVITED:
            # The first request after setting a password activates the account.
            user.status = UserStatus.ACTIVE.value
            await self.user_repository.save_user(user)

        role = await self.role_service.get_role(user.role_id)
        overrides = await self.user_repository.list_permission_overrides(user.id)
        return AuthenticatedUser(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            status=UserStatus(user.status),
            role_id=role.id,
            role_name=role.name,
            permission_keys=self._calculate_effective_permission_keys(role, overrides),
        )

    # ── Own profile ──────────────────────────────────────────────────────────

    async def get_my_profile(self, authenticated_user: AuthenticatedUser) -> MyProfileResponse:
        user = await self._get_user_or_raise(authenticated_user.id)
        user_response = await self._to_response(user)
        return MyProfileResponse(
            **user_response.model_dump(), permission_keys=sorted(authenticated_user.permission_keys)
        )

    async def update_my_profile(
        self, authenticated_user: AuthenticatedUser, request: MyProfileUpdateRequest
    ) -> MyProfileResponse:
        user = await self._get_user_or_raise(authenticated_user.id)
        user.full_name = request.full_name
        await self.user_repository.save_user(user)
        return await self.get_my_profile(authenticated_user)

    # ── Managing users ───────────────────────────────────────────────────────

    async def list_users(self) -> list[UserResponse]:
        users = await self.user_repository.list_users()
        role_names = {role.id: role.name for role in await self.role_service.list_roles()}
        return [self._to_response_with_role_name(user, role_names[user.role_id]) for user in users]

    async def list_disabled_user_ids(self) -> set[uuid.UUID]:
        return {user.id for user in await self.user_repository.list_users() if user.status == UserStatus.DISABLED}

    async def has_account(self, email: str) -> bool:
        """Whether this email already has a Trinity account, in any status."""
        return await self.user_repository.get_user_by_email(email.strip().lower()) is not None

    async def find_active_user_by_email(self, email: str) -> UserResponse | None:
        user = await self.user_repository.get_user_by_email(email.strip().lower())
        if user is None or user.status != UserStatus.ACTIVE:
            return None
        return await self._to_response(user)

    async def get_user(self, user_id: uuid.UUID) -> UserResponse:
        return await self._to_response(await self._get_user_or_raise(user_id))

    async def create_invited_user(
        self,
        email: str,
        full_name: str,
        role_id: uuid.UUID,
        invited_by: AuthenticatedUser | None,
    ) -> InviteLinkResponse:
        """Creates the account in Supabase Auth and here, and returns the link for the admin to copy."""
        email = email.strip().lower()
        if await self.user_repository.get_user_by_email(email) is not None:
            raise ConflictError(f"A user with the email {email} already exists.")

        role = await self.role_service.get_role(role_id)
        if invited_by is not None:
            self._ensure_can_assign_role(role, invited_by)

        generated_link = await self.auth_service.generate_invite_link(email)
        try:
            user = await self.user_repository.add_user(
                User(
                    id=generated_link.user_id,
                    email=email,
                    full_name=full_name,
                    role_id=role.id,
                    status=UserStatus.INVITED.value,
                    invited_by_user_id=invited_by.id if invited_by else None,
                )
            )
        except Exception:
            # Keep Supabase Auth and our database in step: no account there without a user here.
            await self.auth_service.delete_user(generated_link.user_id)
            raise
        await self.audit_log_service.record(
            invited_by, AuditAction.USER_INVITED, user.id, email, {"full_name": full_name, "role": role.name}
        )
        return InviteLinkResponse(
            user=self._to_response_with_role_name(user, role.name), invite_link=generated_link.link
        )

    async def create_first_admin(self, email: str, full_name: str) -> InviteLinkResponse:
        admin_role = await self.role_service.get_role_by_name(ADMIN_ROLE_NAME)
        if await self.user_repository.count_users_with_role(admin_role.id) > 0:
            raise ConflictError("An admin already exists. New admins are invited from the portal.")
        return await self.create_invited_user(email, full_name, admin_role.id, invited_by=None)

    async def is_first_admin_needed(self) -> bool:
        admin_role = await self.role_service.get_role_by_name(ADMIN_ROLE_NAME)
        return await self.user_repository.count_users_with_role(admin_role.id) == 0

    async def create_first_admin_with_password(
        self, request: FirstAdminCreateRequest, expected_setup_code: str
    ) -> UserResponse:
        """The setup page: the first admin chooses their name, email and password in one form.

        Needs the one-time code from the install, and works only while there is no admin,
        so nobody else on the network can make themselves the first admin.
        """
        if not expected_setup_code:
            raise PermissionDeniedError("The setup page is turned off on this Trinity.")
        if not secrets.compare_digest(request.setup_code.encode(), expected_setup_code.encode()):
            raise PermissionDeniedError("This setup link is not valid. Use the link the install printed.")

        await self.user_repository.lock_first_admin_creation()
        if not await self.is_first_admin_needed():
            raise ConflictError("Trinity already has an admin. Log in instead.")
        if await self.user_repository.get_user_by_email(request.email) is not None:
            raise ConflictError(f"A user with the email {request.email} already exists.")

        admin_role = await self.role_service.get_role_by_name(ADMIN_ROLE_NAME)
        user_id = await self.auth_service.create_account_with_password(request.email, request.password)
        try:
            user = await self.user_repository.add_user(
                User(
                    id=user_id,
                    email=request.email,
                    full_name=request.full_name,
                    role_id=admin_role.id,
                    status=UserStatus.ACTIVE.value,
                )
            )
        except Exception:
            # Keep Supabase Auth and our database in step: no account there without a user here.
            await self.auth_service.delete_user(user_id)
            raise
        await self.audit_log_service.record(
            user, AuditAction.USER_FIRST_ADMIN_CREATED, user.id, user.email, {"full_name": user.full_name}
        )
        return self._to_response_with_role_name(user, admin_role.name)

    async def generate_new_invite_link(
        self, user_id: uuid.UUID, acting_user: AuthenticatedUser
    ) -> InviteLinkResponse:
        """For a lost or expired invite, or a forgotten password: a fresh one-time link."""
        user = await self._get_user_or_raise(user_id)
        if user.status == UserStatus.DISABLED:
            raise ConflictError("Enable the user before creating a new link.")

        generated_link: GeneratedLink
        if user.status == UserStatus.INVITED:
            generated_link = await self.auth_service.generate_invite_link(user.email)
        else:
            generated_link = await self.auth_service.generate_password_setup_link(user.email)
        await self.audit_log_service.record(
            acting_user,
            AuditAction.USER_LINK_CREATED,
            user.id,
            user.email,
            {"kind": "invite" if user.status == UserStatus.INVITED else "password_reset"},
        )
        return InviteLinkResponse(user=await self._to_response(user), invite_link=generated_link.link)

    async def change_role(
        self, user_id: uuid.UUID, role_id: uuid.UUID, acting_user: AuthenticatedUser
    ) -> UserResponse:
        user = await self._get_user_or_raise(user_id)
        new_role = await self.role_service.get_role(role_id)
        self._ensure_can_assign_role(new_role, acting_user)

        if new_role.id != user.role_id:
            await self._ensure_not_last_admin(user, action="move the last admin to another role")
            old_role = await self.role_service.get_role(user.role_id)
            user.role_id = new_role.id
            await self.user_repository.save_user(user)
            await self.audit_log_service.record(
                acting_user,
                AuditAction.USER_ROLE_CHANGED,
                user.id,
                user.email,
                {"role": {"from": old_role.name, "to": new_role.name}},
            )
        return self._to_response_with_role_name(user, new_role.name)

    async def disable_user(self, user_id: uuid.UUID, acting_user: AuthenticatedUser) -> UserResponse:
        user = await self._get_user_or_raise(user_id)
        if user.id == acting_user.id:
            raise ConflictError("You cannot disable your own account.")
        if user.status == UserStatus.DISABLED:
            return await self._to_response(user)
        await self._ensure_not_last_admin(user, action="disable the last admin")

        user.status = UserStatus.DISABLED.value
        user.disabled_at = datetime.now(UTC)
        await self.user_repository.save_user(user)
        # Last, so that if Supabase Auth fails the whole change is rolled back.
        await self.auth_service.ban_user(user.id)
        await self.audit_log_service.record(acting_user, AuditAction.USER_DISABLED, user.id, user.email)
        # Their running instances are stopped by the scheduled check (InstanceService.run_scheduled_checks)
        # within a minute; the users module cannot call the instances module, which depends on it.
        return await self._to_response(user)

    async def enable_user(self, user_id: uuid.UUID, acting_user: AuthenticatedUser) -> UserResponse:
        user = await self._get_user_or_raise(user_id)
        if user.status != UserStatus.DISABLED:
            return await self._to_response(user)

        user.status = UserStatus.ACTIVE.value
        user.disabled_at = None
        await self.user_repository.save_user(user)
        await self.auth_service.unban_user(user.id)
        await self.audit_log_service.record(acting_user, AuditAction.USER_ENABLED, user.id, user.email)
        # Instances stopped while the user was disabled stay stopped; the owner or an admin starts them again.
        return await self._to_response(user)

    # ── Quotas ───────────────────────────────────────────────────────────────

    async def get_quota(self, user_id: uuid.UUID) -> UserQuotaResponse:
        user = await self._get_user_or_raise(user_id)
        role = await self.role_service.get_role(user.role_id)
        quota_override = await self.user_repository.get_quota_override(user.id)
        overrides = (
            QuotaOverrideValues.model_validate(quota_override) if quota_override else QuotaOverrideValues()
        )
        role_defaults = (
            QuotaValues(
                maximum_instances=None,
                maximum_cpu_cores=None,
                maximum_memory_in_gigabytes=None,
                maximum_disk_in_gigabytes=None,
            )
            if role.has_no_limits
            else QuotaValues(
                maximum_instances=role.default_maximum_instances,
                maximum_cpu_cores=role.default_maximum_cpu_cores,
                maximum_memory_in_gigabytes=role.default_maximum_memory_in_gigabytes,
                maximum_disk_in_gigabytes=role.default_maximum_disk_in_gigabytes,
            )
        )
        # The person's switch beats everything; then their own numbers; then the role (which may have no limits).
        override_numbers = overrides.model_dump(exclude={"has_no_limits"})
        effective = QuotaValues(
            **{
                field_name: (
                    None
                    if overrides.has_no_limits
                    else override_value
                    if override_value is not None
                    else getattr(role_defaults, field_name)
                )
                for field_name, override_value in override_numbers.items()
            }
        )
        return UserQuotaResponse(effective=effective, role_defaults=role_defaults, overrides=overrides)

    async def replace_quota_overrides(
        self, user_id: uuid.UUID, request: QuotaOverrideValues, acting_user: AuthenticatedUser
    ) -> UserQuotaResponse:
        user = await self._get_user_or_raise(user_id)
        quota_override = await self.user_repository.get_quota_override(user.id) or UserQuotaOverride(
            user_id=user.id, has_no_limits=False
        )
        overrides_before = QuotaOverrideValues.model_validate(quota_override).model_dump()
        quota_override.has_no_limits = request.has_no_limits
        quota_override.maximum_instances = request.maximum_instances
        quota_override.maximum_cpu_cores = request.maximum_cpu_cores
        quota_override.maximum_memory_in_gigabytes = request.maximum_memory_in_gigabytes
        quota_override.maximum_disk_in_gigabytes = request.maximum_disk_in_gigabytes
        quota_override.updated_by_user_id = acting_user.id
        await self.user_repository.save_quota_override(quota_override)
        changes = self.audit_log_service.describe_changes(overrides_before, request.model_dump())
        if changes:
            await self.audit_log_service.record(acting_user, AuditAction.USER_QUOTA_CHANGED, user.id, user.email, changes)
        return await self.get_quota(user.id)

    # ── Permission overrides ─────────────────────────────────────────────────

    async def get_effective_permissions(self, user_id: uuid.UUID) -> EffectivePermissionsResponse:
        user = await self._get_user_or_raise(user_id)
        role = await self.role_service.get_role(user.role_id)
        overrides = await self.user_repository.list_permission_overrides(user.id)
        return EffectivePermissionsResponse(
            role_permission_keys=sorted(self.role_service.get_permission_keys_of_role(role)),
            overrides=[PermissionOverride.model_validate(override) for override in overrides],
            effective_permission_keys=sorted(self._calculate_effective_permission_keys(role, overrides)),
        )

    async def replace_permission_overrides(
        self, user_id: uuid.UUID, request: PermissionOverridesReplaceRequest, acting_user: AuthenticatedUser
    ) -> EffectivePermissionsResponse:
        user = await self._get_user_or_raise(user_id)
        if user.id == acting_user.id:
            raise ConflictError("You cannot change your own permissions.")

        granted_permission_keys = {
            override.permission_key for override in request.overrides if override.effect == PermissionOverrideEffect.GRANT
        }
        missing_permission_keys = granted_permission_keys - acting_user.permission_keys
        if missing_permission_keys:
            raise PermissionDeniedError(
                "You can only grant permissions you have yourself. Missing: " + ", ".join(sorted(missing_permission_keys))
            )

        overrides_before = {
            override.permission_key: override.effect
            for override in await self.user_repository.list_permission_overrides(user.id)
        }
        await self.user_repository.replace_permission_overrides(
            user.id,
            [
                UserPermissionOverride(
                    user_id=user.id,
                    permission_key=override.permission_key.value,
                    effect=override.effect.value,
                    created_by_user_id=acting_user.id,
                )
                for override in request.overrides
            ],
        )
        overrides_after = {override.permission_key.value: override.effect.value for override in request.overrides}
        changes = self.audit_log_service.describe_changes(
            overrides_before, overrides_after | {key: None for key in overrides_before if key not in overrides_after}
        )
        if changes:
            await self.audit_log_service.record(
                acting_user, AuditAction.USER_PERMISSIONS_CHANGED, user.id, user.email, changes
            )
        return await self.get_effective_permissions(user.id)

    async def grant_permission(
        self, user_id: uuid.UUID, permission_key: PermissionKey, acting_user: AuthenticatedUser
    ) -> None:
        """Gives one person one permission, keeping their other overrides (for example approving a request).
        Nothing changes when they already have it. Same rules as replace_permission_overrides."""
        current = await self.get_effective_permissions(user_id)
        if permission_key in current.effective_permission_keys:
            return
        overrides = [override for override in current.overrides if override.permission_key != permission_key]
        if permission_key not in current.role_permission_keys:
            overrides.append(PermissionOverride(permission_key=permission_key, effect=PermissionOverrideEffect.GRANT))
        await self.replace_permission_overrides(
            user_id, PermissionOverridesReplaceRequest(overrides=overrides), acting_user
        )

    async def take_away_permission(
        self, user_id: uuid.UUID, permission_key: PermissionKey, acting_user: AuthenticatedUser
    ) -> None:
        """Takes one permission from one person, keeping their other overrides. When their role gives it,
        a "deny" override takes it away from them only. Admins always have every permission."""
        user = await self._get_user_or_raise(user_id)
        role = await self.role_service.get_role(user.role_id)
        if role.name == ADMIN_ROLE_NAME:
            raise ConflictError("Admins always have every permission. Give them another role first.")
        current = await self.get_effective_permissions(user_id)
        if permission_key not in current.effective_permission_keys:
            return
        overrides = [override for override in current.overrides if override.permission_key != permission_key]
        if permission_key in current.role_permission_keys:
            overrides.append(PermissionOverride(permission_key=permission_key, effect=PermissionOverrideEffect.DENY))
        await self.replace_permission_overrides(
            user_id, PermissionOverridesReplaceRequest(overrides=overrides), acting_user
        )

    async def list_active_user_ids_with_permission(self, permission_key: PermissionKey) -> set[uuid.UUID]:
        """Everyone who is not disabled and has the permission, from their role or their own overrides.
        Invited people who never logged in count too: their access is ready when they arrive."""
        roles = {role.id: role for role in await self.role_service.list_roles()}
        user_ids = set()
        for user in await self.user_repository.list_users():
            if user.status == UserStatus.DISABLED:
                continue
            overrides = await self.user_repository.list_permission_overrides(user.id)
            if permission_key in self._calculate_effective_permission_keys(roles[user.role_id], overrides):
                user_ids.add(user.id)
        return user_ids

    # ── Rules shared by the methods above ────────────────────────────────────

    def _calculate_effective_permission_keys(
        self, role: RoleResponse, overrides: list[UserPermissionOverride]
    ) -> frozenset[PermissionKey]:
        """Role permissions, plus granted ones, minus denied ones. Admins always have everything."""
        permission_keys = set(self.role_service.get_permission_keys_of_role(role))
        if role.name == ADMIN_ROLE_NAME:
            return frozenset(permission_keys)
        for override in overrides:
            if override.effect == PermissionOverrideEffect.GRANT:
                permission_keys.add(PermissionKey(override.permission_key))
            else:
                permission_keys.discard(PermissionKey(override.permission_key))
        return frozenset(permission_keys)

    def _ensure_can_assign_role(self, role: RoleResponse, acting_user: AuthenticatedUser) -> None:
        """Nobody can give someone a role with more permissions than they have themselves."""
        missing_permission_keys = self.role_service.get_permission_keys_of_role(role) - acting_user.permission_keys
        if missing_permission_keys:
            raise PermissionDeniedError(
                f"You cannot assign the role '{role.name}': it has permissions you do not have."
            )

    async def _ensure_not_last_admin(self, user: User, action: str) -> None:
        admin_role = await self.role_service.get_role_by_name(ADMIN_ROLE_NAME)
        if user.role_id != admin_role.id or user.status == UserStatus.DISABLED:
            return
        if await self.user_repository.count_enabled_users_with_role(admin_role.id) <= 1:
            raise ConflictError(f"You cannot {action}. Make someone else an admin first.")

    async def _get_user_or_raise(self, user_id: uuid.UUID) -> User:
        user = await self.user_repository.get_user_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    async def _to_response(self, user: User) -> UserResponse:
        role = await self.role_service.get_role(user.role_id)
        return self._to_response_with_role_name(user, role.name)

    @staticmethod
    def _to_response_with_role_name(user: User, role_name: str) -> UserResponse:
        return UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            status=UserStatus(user.status),
            role_id=user.role_id,
            role_name=role_name,
            invited_by_user_id=user.invited_by_user_id,
            disabled_at=user.disabled_at,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )
