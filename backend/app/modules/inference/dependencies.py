"""Builds the inference repository and service for FastAPI dependency injection, and finds out who sent a
gateway request."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import DatabaseSession, get_session_factory
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.logging import bind_log_context
from app.modules.api_keys.dependencies import get_api_key_service
from app.modules.api_keys.service import ApiKeyService, looks_like_api_key
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.auth.dependencies import get_auth_service
from app.modules.auth.service import AuthService
from app.modules.inference.repository import InferenceRepository
from app.modules.inference.schemas import GatewayCaller
from app.modules.inference.service import InferenceService
from app.modules.language_models.dependencies import get_language_model_service
from app.modules.language_models.service import LanguageModelService
from app.modules.nodes.dependencies import get_node_service
from app.modules.nodes.service import NodeService
from app.modules.system_settings.dependencies import get_system_settings_service
from app.modules.roles.schemas import PermissionKey
from app.modules.system_settings.service import SystemSettingsService
from app.modules.users.dependencies import get_current_user, get_user_service
from app.modules.users.service import UserService

gateway_token_reader = HTTPBearer(auto_error=False, description="A Trinity API key, or a portal login")


def get_inference_repository(
    database_session: DatabaseSession,
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> InferenceRepository:
    return InferenceRepository(database_session, session_factory)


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


async def get_gateway_caller(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(gateway_token_reader)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    user_service: Annotated[UserService, Depends(get_user_service)],
    api_key_service: Annotated[ApiKeyService, Depends(get_api_key_service)],
) -> GatewayCaller:
    """Who sent a gateway request: an API key ("Authorization: Bearer trinity_..."), or a portal login (the
    portal's own chat). Either way the person must be active and have language_models.use."""
    if credentials is None:
        raise AuthenticationError("Send an API key: Authorization: Bearer trinity_… (make one in the portal).")
    api_key_id = None
    if looks_like_api_key(credentials.credentials):
        owner = await api_key_service.find_owner(credentials.credentials)
        api_key_id = owner.api_key_id
        caller = await user_service.get_authenticated_user_by_id(owner.user_id)
    else:
        caller = await get_current_user(credentials, auth_service, user_service)
    bind_log_context(user_id=str(caller.id))
    if PermissionKey.LANGUAGE_MODELS_USE not in caller.permission_keys:
        raise PermissionDeniedError("You do not have permission to use language models (language_models.use).")
    return GatewayCaller(user=caller, api_key_id=api_key_id)
