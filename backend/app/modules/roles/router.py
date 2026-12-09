"""HTTP endpoints for roles and permissions. Endpoints only call RoleService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.roles.dependencies import get_role_service
from app.modules.roles.schemas import (
    PermissionKey,
    PermissionResponse,
    RoleCreateRequest,
    RolePermissionsReplaceRequest,
    RoleResponse,
    RoleUpdateRequest,
)
from app.modules.roles.service import RoleService
from app.modules.users.dependencies import require_any_permission, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api", tags=["roles"])

RoleServiceDependency = Annotated[RoleService, Depends(get_role_service)]
RoleManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.ROLES_MANAGE))]
# People who assign roles (when approving access or editing users) need to see the list too.
RoleViewer = Annotated[
    AuthenticatedUser,
    Depends(
        require_any_permission(
            PermissionKey.ROLES_MANAGE, PermissionKey.USERS_MANAGE, PermissionKey.ACCESS_REQUESTS_REVIEW
        )
    ),
]


@router.get("/permissions", response_model=list[PermissionResponse])
async def list_permissions(role_manager: RoleManager, role_service: RoleServiceDependency):
    return await role_service.list_permissions()


@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(role_viewer: RoleViewer, role_service: RoleServiceDependency):
    return await role_service.list_roles()


@router.get("/roles/{role_id}", response_model=RoleResponse)
async def get_role(role_id: uuid.UUID, role_viewer: RoleViewer, role_service: RoleServiceDependency):
    return await role_service.get_role(role_id)


@router.post("/roles", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(request: RoleCreateRequest, role_manager: RoleManager, role_service: RoleServiceDependency):
    return await role_service.create_role(request, role_manager.permission_keys, role_manager)


@router.patch("/roles/{role_id}", response_model=RoleResponse)
async def update_role(
    role_id: uuid.UUID, request: RoleUpdateRequest, role_manager: RoleManager, role_service: RoleServiceDependency
):
    return await role_service.update_role(role_id, request, role_manager)


@router.put("/roles/{role_id}/permissions", response_model=RoleResponse)
async def replace_role_permissions(
    role_id: uuid.UUID,
    request: RolePermissionsReplaceRequest,
    role_manager: RoleManager,
    role_service: RoleServiceDependency,
):
    return await role_service.replace_role_permissions(
        role_id, request.permission_keys, role_manager.permission_keys, role_manager
    )


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(role_id: uuid.UUID, role_manager: RoleManager, role_service: RoleServiceDependency) -> None:
    await role_service.delete_role(role_id, role_manager)
