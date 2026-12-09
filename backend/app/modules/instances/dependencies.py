"""Builds the instances repository and service, for FastAPI dependency injection and for app/worker.py."""

from typing import Annotated

from fastapi import Depends

from app.core.configuration import Settings, get_settings
from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.instances.repository import InstanceRepository
from app.modules.instances.service import InstanceService
from app.modules.nodes.dependencies import get_node_service
from app.modules.nodes.service import NodeService
from app.modules.roles.dependencies import get_role_service
from app.modules.roles.service import RoleService
from app.modules.ssh_keys.dependencies import get_ssh_key_service
from app.modules.ssh_keys.service import SshKeyService
from app.modules.users.dependencies import get_user_service
from app.modules.users.service import UserService


def get_instance_repository(database_session: DatabaseSession) -> InstanceRepository:
    return InstanceRepository(database_session)


def get_instance_service(
    instance_repository: Annotated[InstanceRepository, Depends(get_instance_repository)],
    node_service: Annotated[NodeService, Depends(get_node_service)],
    ssh_key_service: Annotated[SshKeyService, Depends(get_ssh_key_service)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    role_service: Annotated[RoleService, Depends(get_role_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InstanceService:
    return InstanceService(
        instance_repository, node_service, ssh_key_service, user_service, role_service, audit_log_service, settings
    )
