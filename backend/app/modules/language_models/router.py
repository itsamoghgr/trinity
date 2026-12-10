"""HTTP endpoints for the language model library.

    GET    /api/language-models           the library (any of the three language model permissions)
    POST   /api/language-models/check     what Trinity finds out about a Hugging Face model; saves nothing
    POST   /api/language-models           add a model (language_models.add)
    DELETE /api/language-models/{id}      remove one (language_models.manage, or whoever added it)
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.language_models.dependencies import get_language_model_service
from app.modules.language_models.schemas import (
    LanguageModelAddRequest,
    LanguageModelCheckRequest,
    LanguageModelCheckResponse,
    LanguageModelResponse,
)
from app.modules.language_models.service import LanguageModelService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_any_permission, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/language-models", tags=["language_models"])

LanguageModelServiceDependency = Annotated[LanguageModelService, Depends(get_language_model_service)]
LanguageModelViewer = Annotated[
    AuthenticatedUser,
    Depends(
        require_any_permission(
            PermissionKey.LANGUAGE_MODELS_USE, PermissionKey.LANGUAGE_MODELS_ADD, PermissionKey.LANGUAGE_MODELS_MANAGE
        )
    ),
]
LanguageModelAdder = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.LANGUAGE_MODELS_ADD))]


@router.get("", response_model=list[LanguageModelResponse])
async def list_models(current_user: LanguageModelViewer, language_model_service: LanguageModelServiceDependency):
    return await language_model_service.list_models(current_user)


@router.post(
    "/check",
    response_model=LanguageModelCheckResponse,
    dependencies=[Depends(require_permission(PermissionKey.LANGUAGE_MODELS_ADD))],
)
async def check_model(request: LanguageModelCheckRequest, language_model_service: LanguageModelServiceDependency):
    return await language_model_service.check_model(request)


@router.post("", response_model=LanguageModelResponse, status_code=status.HTTP_201_CREATED)
async def add_model(
    request: LanguageModelAddRequest,
    current_user: LanguageModelAdder,
    language_model_service: LanguageModelServiceDependency,
):
    return await language_model_service.add_model(request, current_user)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_model(
    model_id: uuid.UUID, current_user: LanguageModelViewer, language_model_service: LanguageModelServiceDependency
) -> None:
    """The service checks that the caller has language_models.manage or added this model."""
    await language_model_service.remove_model(model_id, current_user)
