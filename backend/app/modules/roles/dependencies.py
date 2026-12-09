"""Builds the roles repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.roles.repository import RoleRepository
from app.modules.roles.service import RoleService


def get_role_repository(database_session: DatabaseSession) -> RoleRepository:
    return RoleRepository(database_session)


def get_role_service(
    role_repository: Annotated[RoleRepository, Depends(get_role_repository)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> RoleService:
    return RoleService(role_repository, audit_log_service)
