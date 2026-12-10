"""Builds the language models repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.language_models.repository import LanguageModelRepository
from app.modules.language_models.service import LanguageModelService
from app.modules.nodes.dependencies import get_node_service
from app.modules.nodes.service import NodeService
from app.modules.system_settings.dependencies import get_system_settings_service
from app.modules.system_settings.service import SystemSettingsService
from app.modules.users.dependencies import get_user_service
from app.modules.users.service import UserService


def get_language_model_repository(database_session: DatabaseSession) -> LanguageModelRepository:
    return LanguageModelRepository(database_session)


def get_language_model_service(
    language_model_repository: Annotated[LanguageModelRepository, Depends(get_language_model_repository)],
    node_service: Annotated[NodeService, Depends(get_node_service)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    system_settings_service: Annotated[SystemSettingsService, Depends(get_system_settings_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> LanguageModelService:
    return LanguageModelService(
        language_model_repository, node_service, user_service, system_settings_service, audit_log_service
    )
