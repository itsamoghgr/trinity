"""HTTP endpoints for users. Endpoints only call UserService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.configuration import Settings, get_settings
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import (
    CurrentUser,
    get_user_service,
    require_any_permission,
    require_permission,
)
from app.modules.users.schemas import (
    AuthenticatedUser,
    EffectivePermissionsResponse,
    FirstAdminCreateRequest,
    FirstAdminStatusResponse,
    InviteLinkResponse,
    MyProfileResponse,
    MyProfileUpdateRequest,
    PermissionOverridesReplaceRequest,
    QuotaOverrideValues,
    UserInviteRequest,
    UserQuotaResponse,
    UserResponse,
    UserRoleUpdateRequest,
)
from app.modules.users.service import UserService

router = APIRouter(prefix="/api/users", tags=["users"])

UserServiceDependency = Annotated[UserService, Depends(get_user_service)]
UserViewer = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.USERS_VIEW))]
UserManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.USERS_MANAGE))]
QuotaManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.QUOTAS_MANAGE))]
RoleManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.ROLES_MANAGE))]
PermissionViewer = Annotated[
    AuthenticatedUser, Depends(require_any_permission(PermissionKey.ROLES_MANAGE, PermissionKey.USERS_VIEW))
]


# ── First admin (setup page). Public: no login exists yet. Before /{user_id}. ──


@router.get("/first-admin", response_model=FirstAdminStatusResponse)
async def get_first_admin_status(user_service: UserServiceDependency):
    return FirstAdminStatusResponse(is_needed=await user_service.is_first_admin_needed())


@router.post("/first-admin", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_first_admin(
    request: FirstAdminCreateRequest,
    user_service: UserServiceDependency,
    settings: Annotated[Settings, Depends(get_settings)],
):
    """Works once, with the setup code from the install, while Trinity has no admin."""
    return await user_service.create_first_admin_with_password(request, settings.first_admin_setup_code)


# ── Own profile. Declared before /{user_id} so "me" is never read as an id. ───────


@router.get("/me", response_model=MyProfileResponse)
async def get_my_profile(current_user: CurrentUser, user_service: UserServiceDependency):
    return await user_service.get_my_profile(current_user)


@router.patch("/me", response_model=MyProfileResponse)
async def update_my_profile(
    request: MyProfileUpdateRequest, current_user: CurrentUser, user_service: UserServiceDependency
):
    return await user_service.update_my_profile(current_user, request)


@router.get("/me/quota", response_model=UserQuotaResponse)
async def get_my_quota(current_user: CurrentUser, user_service: UserServiceDependency):
    return await user_service.get_quota(current_user.id)


# ── Managing other users ─────────────────────────────────────────────────────


@router.get("", response_model=list[UserResponse])
async def list_users(user_viewer: UserViewer, user_service: UserServiceDependency):
    return await user_service.list_users()


@router.post("", response_model=InviteLinkResponse, status_code=status.HTTP_201_CREATED)
async def invite_user(request: UserInviteRequest, user_manager: UserManager, user_service: UserServiceDependency):
    return await user_service.create_invited_user(
        request.email, request.full_name, request.role_id, invited_by=user_manager
    )


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(user_id: uuid.UUID, user_viewer: UserViewer, user_service: UserServiceDependency):
    return await user_service.get_user(user_id)


@router.patch("/{user_id}/role", response_model=UserResponse)
async def change_role(
    user_id: uuid.UUID,
    request: UserRoleUpdateRequest,
    user_manager: UserManager,
    user_service: UserServiceDependency,
):
    return await user_service.change_role(user_id, request.role_id, user_manager)


@router.post("/{user_id}/disable", response_model=UserResponse)
async def disable_user(user_id: uuid.UUID, user_manager: UserManager, user_service: UserServiceDependency):
    return await user_service.disable_user(user_id, user_manager)


@router.post("/{user_id}/enable", response_model=UserResponse)
async def enable_user(user_id: uuid.UUID, user_manager: UserManager, user_service: UserServiceDependency):
    return await user_service.enable_user(user_id, user_manager)


@router.post("/{user_id}/invite-link", response_model=InviteLinkResponse)
async def generate_new_invite_link(
    user_id: uuid.UUID, user_manager: UserManager, user_service: UserServiceDependency
):
    return await user_service.generate_new_invite_link(user_id, user_manager)


@router.get("/{user_id}/quota", response_model=UserQuotaResponse)
async def get_user_quota(user_id: uuid.UUID, user_viewer: UserViewer, user_service: UserServiceDependency):
    return await user_service.get_quota(user_id)


@router.put("/{user_id}/quota", response_model=UserQuotaResponse)
async def replace_user_quota_overrides(
    user_id: uuid.UUID,
    request: QuotaOverrideValues,
    quota_manager: QuotaManager,
    user_service: UserServiceDependency,
):
    return await user_service.replace_quota_overrides(user_id, request, quota_manager)


@router.get("/{user_id}/effective-permissions", response_model=EffectivePermissionsResponse)
async def get_effective_permissions(
    user_id: uuid.UUID, permission_viewer: PermissionViewer, user_service: UserServiceDependency
):
    return await user_service.get_effective_permissions(user_id)


@router.put("/{user_id}/permission-overrides", response_model=EffectivePermissionsResponse)
async def replace_permission_overrides(
    user_id: uuid.UUID,
    request: PermissionOverridesReplaceRequest,
    role_manager: RoleManager,
    user_service: UserServiceDependency,
):
    return await user_service.replace_permission_overrides(user_id, request, role_manager)
