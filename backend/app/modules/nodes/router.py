"""HTTP endpoints for nodes (the Mac Studios). Endpoints call NodeService.

Removing a Mac together with its instances also calls InstanceService, which marks them deleted:
NodeService cannot do that itself, because InstanceService already depends on it.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.configuration import Settings, get_settings
from app.modules.instances.dependencies import get_instance_service
from app.modules.instances.service import InstanceService
from app.modules.nodes.dependencies import get_agent_token, get_node_service
from app.modules.nodes.schemas import (
    BackupCopyPlan,
    BackupCopySettingsRequest,
    HeartbeatRequest,
    NodeJoinCodeResponse,
    NodeJoinRequest,
    NodeRegistrationRequest,
    NodeRegistrationResponse,
    NodeResponse,
    NodeUpdateRequest,
)
from app.modules.nodes.service import NodeService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/nodes", tags=["nodes"])

NodeServiceDependency = Annotated[NodeService, Depends(get_node_service)]
InstanceServiceDependency = Annotated[InstanceService, Depends(get_instance_service)]
NodeViewer = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.NODES_VIEW))]
NodeManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.NODES_MANAGE))]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=list[NodeResponse])
async def list_nodes(node_viewer: NodeViewer, node_service: NodeServiceDependency):
    return await node_service.list_nodes()


@router.post("", response_model=NodeRegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register_node(
    request: NodeRegistrationRequest, node_manager: NodeManager, node_service: NodeServiceDependency
):
    return await node_service.register_node(request, node_manager)


# These come before /{node_id}, which would otherwise read "join" and "join-code" as a Mac's id.


@router.post("/join", response_model=NodeRegistrationResponse, status_code=status.HTTP_201_CREATED)
async def join_node(request: NodeJoinRequest, settings: SettingsDependency, node_service: NodeServiceDependency):
    """Called by setup-mac.sh node: the Mac adds itself with the join code instead of a user login."""
    return await node_service.join_node(request, settings.node_join_code)


@router.get("/join-code", response_model=NodeJoinCodeResponse)
async def get_join_code(node_manager: NodeManager, settings: SettingsDependency, node_service: NodeServiceDependency):
    return await node_service.get_join_code(settings.node_join_code)


@router.post("/join-code", response_model=NodeJoinCodeResponse)
async def replace_join_code(
    node_manager: NodeManager, settings: SettingsDependency, node_service: NodeServiceDependency
):
    """A new join code; the old one stops working."""
    return await node_service.replace_join_code(settings.node_join_code, node_manager)


@router.get("/{node_id}", response_model=NodeResponse)
async def get_node(node_id: uuid.UUID, node_viewer: NodeViewer, node_service: NodeServiceDependency):
    return await node_service.get_node(node_id)


@router.patch("/{node_id}", response_model=NodeResponse)
async def update_node(
    node_id: uuid.UUID, request: NodeUpdateRequest, node_manager: NodeManager, node_service: NodeServiceDependency
):
    return await node_service.update_node(node_id, request, node_manager)


@router.post("/{node_id}/inference-engine/restart", response_model=NodeResponse)
async def restart_inference_engine(node_id: uuid.UUID, node_manager: NodeManager, node_service: NodeServiceDependency):
    """Restarts exo on the Mac. Every model loaded on it is unloaded."""
    return await node_service.restart_inference_engine(node_id, node_manager)


@router.delete("/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_node(
    node_id: uuid.UUID,
    node_manager: NodeManager,
    node_service: NodeServiceDependency,
    instance_service: InstanceServiceDependency,
    remove_instances: Annotated[
        bool, Query(description="Also mark its instances deleted. Only for a Mac that stopped reporting.")
    ] = False,
) -> None:
    """A Mac without instances, or with remove_instances a dead one with them. Its node-agent is refused from then on."""
    if remove_instances:
        await instance_service.remove_instances_of_silent_node(node_id, node_manager)
    await node_service.remove_node(node_id, node_manager)


@router.post("/{node_id}/heartbeat", response_model=NodeResponse)
async def record_heartbeat(
    node_id: uuid.UUID,
    report: HeartbeatRequest,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    node_service: NodeServiceDependency,
):
    """Called by the node-agent on the Mac, with its agent token instead of a user login."""
    return await node_service.record_heartbeat(node_id, agent_token, report)


@router.put("/{node_id}/backup-copy", response_model=BackupCopyPlan)
async def set_backup_copy_settings(
    node_id: uuid.UUID,
    request: BackupCopySettingsRequest,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    node_service: NodeServiceDependency,
):
    """Called by setup-mac.sh with the Mac's agent token: the user it runs as (and on Mac #1 its copying key)."""
    return await node_service.set_backup_copy_settings(node_id, agent_token, request)


@router.get("/{node_id}/backup-copy", response_model=BackupCopyPlan)
async def get_backup_copy_plan(
    node_id: uuid.UUID,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    node_service: NodeServiceDependency,
):
    """Called with a Mac's agent token: the other Macs to copy database backups to, and whose copies to let in."""
    return await node_service.get_backup_copy_plan(node_id, agent_token)
