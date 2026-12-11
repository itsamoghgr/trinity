"""HTTP endpoints for API keys to the language model gateway. Endpoints only call ApiKeyService.

    GET    /api/api-keys          my keys (language_models.use)
    POST   /api/api-keys          make a key; the answer is the only time the key is shown
    GET    /api/api-keys/all      everyone's keys (language_models.manage)
    DELETE /api/api-keys/{id}     revoke a key: my own, or anyone's with language_models.manage
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.api_keys.dependencies import get_api_key_service
from app.modules.api_keys.schemas import ApiKeyCreatedResponse, ApiKeyCreateRequest, ApiKeyResponse
from app.modules.api_keys.service import ApiKeyService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import CurrentUser, require_any_permission, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/api-keys", tags=["api_keys"])

ApiKeyServiceDependency = Annotated[ApiKeyService, Depends(get_api_key_service)]
LanguageModelUser = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.LANGUAGE_MODELS_USE))]


@router.get("", response_model=list[ApiKeyResponse])
async def list_my_keys(current_user: LanguageModelUser, api_key_service: ApiKeyServiceDependency):
    return await api_key_service.list_my_keys(current_user)


@router.post("", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_key(
    request: ApiKeyCreateRequest, current_user: LanguageModelUser, api_key_service: ApiKeyServiceDependency
):
    return await api_key_service.create_key(current_user, request)


@router.get(
    "/all",
    response_model=list[ApiKeyResponse],
    dependencies=[Depends(require_permission(PermissionKey.LANGUAGE_MODELS_MANAGE))],
)
async def list_all_keys(api_key_service: ApiKeyServiceDependency):
    return await api_key_service.list_all_keys()


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_any_permission(PermissionKey.LANGUAGE_MODELS_USE, PermissionKey.LANGUAGE_MODELS_MANAGE))
    ],
)
async def revoke_key(key_id: uuid.UUID, current_user: CurrentUser, api_key_service: ApiKeyServiceDependency) -> None:
    """The service checks it is the caller's own key, or that they have language_models.manage."""
    await api_key_service.revoke_key(key_id, current_user)
