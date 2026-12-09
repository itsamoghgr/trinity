"""Builds the audit log repository and service, for FastAPI dependency injection and for app/worker.py."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.audit_logs.repository import AuditLogRepository
from app.modules.audit_logs.service import AuditLogService


def get_audit_log_repository(database_session: DatabaseSession) -> AuditLogRepository:
    return AuditLogRepository(database_session)


def get_audit_log_service(
    audit_log_repository: Annotated[AuditLogRepository, Depends(get_audit_log_repository)],
) -> AuditLogService:
    return AuditLogService(audit_log_repository)
