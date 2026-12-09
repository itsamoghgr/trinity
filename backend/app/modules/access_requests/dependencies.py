"""Builds the access requests repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.access_requests.repository import AccessRequestRepository
from app.modules.access_requests.service import AccessRequestService
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.users.dependencies import get_user_service
from app.modules.users.service import UserService


def get_access_request_repository(database_session: DatabaseSession) -> AccessRequestRepository:
    return AccessRequestRepository(database_session)


def get_access_request_service(
    access_request_repository: Annotated[AccessRequestRepository, Depends(get_access_request_repository)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> AccessRequestService:
    return AccessRequestService(access_request_repository, user_service, audit_log_service)
