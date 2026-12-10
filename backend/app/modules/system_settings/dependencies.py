"""Builds the system settings repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.system_settings.repository import SystemSettingsRepository
from app.modules.system_settings.service import SystemSettingsService


def get_system_settings_repository(database_session: DatabaseSession) -> SystemSettingsRepository:
    return SystemSettingsRepository(database_session)


def get_system_settings_service(
    system_settings_repository: Annotated[SystemSettingsRepository, Depends(get_system_settings_repository)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> SystemSettingsService:
    return SystemSettingsService(system_settings_repository, audit_log_service)
