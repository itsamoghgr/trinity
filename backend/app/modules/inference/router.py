"""HTTP endpoints for the language models loaded on the Macs. Endpoints only call InferenceService.

    GET    /api/inference/loads             what is loaded, where, and how much memory (any language model permission)
    POST   /api/inference/loads             load a model (language_models.manage); 409 "busy" when no Macs have room
    DELETE /api/inference/loads/{id}        unload it (language_models.manage)
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.inference.dependencies import get_inference_service
from app.modules.inference.schemas import LanguageModelLoadRequest, LanguageModelLoadResponse
from app.modules.inference.service import InferenceService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_any_permission, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/inference", tags=["inference"])

InferenceServiceDependency = Annotated[InferenceService, Depends(get_inference_service)]
LanguageModelViewer = Annotated[
    AuthenticatedUser,
    Depends(
        require_any_permission(
            PermissionKey.LANGUAGE_MODELS_USE, PermissionKey.LANGUAGE_MODELS_ADD, PermissionKey.LANGUAGE_MODELS_MANAGE
        )
    ),
]
LanguageModelManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.LANGUAGE_MODELS_MANAGE))]


@router.get("/loads", response_model=list[LanguageModelLoadResponse])
async def list_loads(current_user: LanguageModelViewer, inference_service: InferenceServiceDependency):
    return await inference_service.list_loads()


@router.post("/loads", response_model=LanguageModelLoadResponse, status_code=status.HTTP_201_CREATED)
async def load_model(
    request: LanguageModelLoadRequest, current_user: LanguageModelManager, inference_service: InferenceServiceDependency
):
    return await inference_service.load_model(request.language_model_id, current_user)


@router.delete("/loads/{load_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unload(load_id: uuid.UUID, current_user: LanguageModelManager, inference_service: InferenceServiceDependency):
    await inference_service.unload(load_id, current_user)
