"""HTTP endpoints for instances and base images. Endpoints only call InstanceService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import PlainTextResponse

from app.modules.instances.dependencies import get_instance_service
from app.modules.instances.schemas import InstanceCreateRequest, InstanceImageResponse, InstanceResponse
from app.modules.instances.service import InstanceService
from app.modules.nodes.dependencies import get_agent_token
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import CurrentUser, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api", tags=["instances"])

InstanceServiceDependency = Annotated[InstanceService, Depends(get_instance_service)]
InstanceCreator = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.INSTANCES_CREATE))]


@router.get("/instances/ssh-jump-keys", response_class=PlainTextResponse)
async def get_ssh_jump_authorized_keys(
    node_id: uuid.UUID,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    instance_service: InstanceServiceDependency,
):
    """Called by sshd on a Mac (AuthorizedKeysCommand), with that Mac's agent token instead of a user login.

    Returns an authorized_keys file for the Mac's trinity-jump account.
    """
    return await instance_service.build_ssh_jump_authorized_keys(node_id, agent_token)


@router.get("/instance-images", response_model=list[InstanceImageResponse])
async def list_images(current_user: CurrentUser, instance_service: InstanceServiceDependency):
    return await instance_service.list_images()


@router.get("/instances", response_model=list[InstanceResponse])
async def list_instances(
    current_user: CurrentUser,
    instance_service: InstanceServiceDependency,
    everyone: Annotated[bool, Query(description="Everyone's instances (needs instances.view_all)")] = False,
):
    return await instance_service.list_instances(current_user, everyone)


@router.post("/instances", response_model=InstanceResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_instance(
    request: InstanceCreateRequest, instance_creator: InstanceCreator, instance_service: InstanceServiceDependency
):
    """Returns straight away with status "pending"; the VM is created in the background."""
    return await instance_service.create_instance(request, instance_creator)


@router.get("/instances/{instance_id}", response_model=InstanceResponse)
async def get_instance(instance_id: uuid.UUID, current_user: CurrentUser, instance_service: InstanceServiceDependency):
    return await instance_service.get_instance(instance_id, current_user)


@router.post("/instances/{instance_id}/start", response_model=InstanceResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_instance(
    instance_id: uuid.UUID, current_user: CurrentUser, instance_service: InstanceServiceDependency
):
    return await instance_service.start_instance(instance_id, current_user)


@router.post("/instances/{instance_id}/stop", response_model=InstanceResponse, status_code=status.HTTP_202_ACCEPTED)
async def stop_instance(
    instance_id: uuid.UUID, current_user: CurrentUser, instance_service: InstanceServiceDependency
):
    return await instance_service.stop_instance(instance_id, current_user)


@router.delete("/instances/{instance_id}", response_model=InstanceResponse, status_code=status.HTTP_202_ACCEPTED)
async def delete_instance(
    instance_id: uuid.UUID, current_user: CurrentUser, instance_service: InstanceServiceDependency
):
    return await instance_service.delete_instance(instance_id, current_user)
