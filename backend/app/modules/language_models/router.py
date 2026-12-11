"""HTTP endpoints for the language model library.

    GET    /api/language-models           the library (any of the three language model permissions)
    GET    /api/language-models/{id}      one model, with its copies on the Macs (same permissions)
    GET    /api/language-models/search?query=…   MLX text models on Hugging Face (language_models.add)
    POST   /api/language-models/check     what Trinity finds out about a Hugging Face model; saves nothing
    POST   /api/language-models           add a model (language_models.add)
    DELETE /api/language-models/{id}      remove one (language_models.manage, or whoever added it)

    For a Mac's node-agent, with its agent token:
    GET    /api/language-models/inference-engine-settings?node_id=…   the secrets exo needs on that Mac
    GET    /api/language-models/copies/plan?node_id=…                 the models it should have, and where from
    PUT    /api/language-models/copies/report?node_id=…               how its copies are going
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.inference.dependencies import get_inference_service
from app.modules.inference.service import InferenceService
from app.modules.language_models.dependencies import get_language_model_service
from app.modules.language_models.schemas import (
    CopyPlanResponse,
    CopyReportRequest,
    HuggingFaceSearchResult,
    InferenceEngineSettingsResponse,
    LanguageModelAddRequest,
    LanguageModelCheckRequest,
    LanguageModelCheckResponse,
    LanguageModelResponse,
    SearchText,
)
from app.modules.language_models.service import LanguageModelService
from app.modules.nodes.dependencies import get_agent_token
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


@router.get("/inference-engine-settings", response_model=InferenceEngineSettingsResponse)
async def get_inference_engine_settings(
    node_id: uuid.UUID,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    language_model_service: LanguageModelServiceDependency,
):
    """Called by the node-agent with the Mac's agent token instead of a user login."""
    return await language_model_service.get_inference_engine_settings(node_id, agent_token)


@router.get("/copies/plan", response_model=CopyPlanResponse)
async def plan_copies(
    node_id: uuid.UUID,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    language_model_service: LanguageModelServiceDependency,
):
    """Called by the node-agent after every heartbeat: the models its Mac should have, and where to get each."""
    return await language_model_service.plan_copies(node_id, agent_token)


@router.put("/copies/report", status_code=status.HTTP_204_NO_CONTENT)
async def report_copies(
    node_id: uuid.UUID,
    request: CopyReportRequest,
    agent_token: Annotated[str | None, Depends(get_agent_token)],
    language_model_service: LanguageModelServiceDependency,
) -> None:
    await language_model_service.report_copies(node_id, agent_token, request)


@router.get(
    "/search",
    response_model=list[HuggingFaceSearchResult],
    dependencies=[Depends(require_permission(PermissionKey.LANGUAGE_MODELS_ADD))],
)
async def search_models(query: SearchText, language_model_service: LanguageModelServiceDependency):
    return await language_model_service.search_models(query)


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


@router.get("/{model_id}", response_model=LanguageModelResponse)
async def get_model(
    model_id: uuid.UUID, current_user: LanguageModelViewer, language_model_service: LanguageModelServiceDependency
):
    return await language_model_service.get_model(model_id, current_user)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_model(
    model_id: uuid.UUID,
    current_user: LanguageModelViewer,
    language_model_service: LanguageModelServiceDependency,
    inference_service: Annotated[InferenceService, Depends(get_inference_service)],
) -> None:
    """The service checks that the caller has language_models.manage or added this model. A loaded model is
    refused (InferenceService cannot be asked by LanguageModelService, which it depends on). Its copies on the
    Macs go with it: each node-agent deletes the files once the model is no longer in its plan."""
    await inference_service.ensure_model_is_not_loaded(model_id)
    await language_model_service.remove_model(model_id, current_user)
