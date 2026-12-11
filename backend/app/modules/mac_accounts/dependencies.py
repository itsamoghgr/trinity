"""Builds the Mac accounts repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.mac_accounts.repository import MacAccountRepository
from app.modules.mac_accounts.service import MacAccountService
from app.modules.nodes.dependencies import get_node_service
from app.modules.nodes.service import NodeService
from app.modules.ssh_keys.dependencies import get_ssh_key_service
from app.modules.ssh_keys.service import SshKeyService
from app.modules.users.dependencies import get_user_service
from app.modules.users.service import UserService


def get_mac_account_repository(database_session: DatabaseSession) -> MacAccountRepository:
    return MacAccountRepository(database_session)


def get_mac_account_service(
    mac_account_repository: Annotated[MacAccountRepository, Depends(get_mac_account_repository)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    ssh_key_service: Annotated[SshKeyService, Depends(get_ssh_key_service)],
    node_service: Annotated[NodeService, Depends(get_node_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> MacAccountService:
    return MacAccountService(mac_account_repository, user_service, ssh_key_service, node_service, audit_log_service)
