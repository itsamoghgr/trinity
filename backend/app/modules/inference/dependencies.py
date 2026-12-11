"""Builds the inference repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.inference.repository import InferenceRepository
from app.modules.inference.service import InferenceService
from app.modules.language_models.dependencies import get_language_model_service
from app.modules.language_models.service import LanguageModelService
from app.modules.nodes.dependencies import get_node_service
from app.modules.nodes.service import NodeService
from app.modules.system_settings.dependencies import get_system_settings_service
from app.modules.system_settings.service import SystemSettingsService
from app.modules.users.dependencies import get_user_service
from app.modules.users.service import UserService


def get_inference_repository(database_session: DatabaseSession) -> InferenceRepository:
    return InferenceRepository(database_session)


def get_inference_service(
    inference_repository: Annotated[InferenceRepository, Depends(get_inference_repository)],
    language_model_service: Annotated[LanguageModelService, Depends(get_language_model_service)],
    node_service: Annotated[NodeService, Depends(get_node_service)],
    system_settings_service: Annotated[SystemSettingsService, Depends(get_system_settings_service)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> InferenceService:
    return InferenceService(
        inference_repository, language_model_service, node_service, system_settings_service, user_service,
        audit_log_service,
    )
