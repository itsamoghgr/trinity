"""Builds the API keys repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.service import ApiKeyService
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.users.dependencies import get_user_service
from app.modules.users.service import UserService


def get_api_key_repository(database_session: DatabaseSession) -> ApiKeyRepository:
    return ApiKeyRepository(database_session)


def get_api_key_service(
    api_key_repository: Annotated[ApiKeyRepository, Depends(get_api_key_repository)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> ApiKeyService:
    return ApiKeyService(api_key_repository, user_service, audit_log_service)
