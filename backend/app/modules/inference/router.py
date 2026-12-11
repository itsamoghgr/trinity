"""HTTP endpoints for the language models loaded on the Macs, and the gateway to them. Endpoints only call
InferenceService.

    GET    /api/inference/loads         what is loaded, where, and how much memory (any language model permission)
    POST   /api/inference/loads         load a model (language_models.manage); 503 "busy" when no Macs have room
    DELETE /api/inference/loads/{id}    unload it (language_models.manage)
    GET    /api/inference/usage?scope=  requests and tokens, last 30 days: mine, or everyone's (manage)
    GET    /api/inference/memory        each Mac's memory: macOS, instances, models, free (any permission)
    GET    /api/inference/speed         each model's speed and requests, last 7 days, everyone's (any permission)
    GET    /api/inference/speed/{id}    one model's speed and use per day, last 30 days, everyone's (any permission)

The gateway, OpenAI-compatible, with an API key or a portal login and language_models.use. Errors come in
OpenAI's shape ({"error": {"message": ...}}):
    GET    /v1/models                   the library's models
    POST   /v1/chat/completions         a chat answer, streamed when "stream" is true; an unloaded model is
                                        loaded first, and the request waits for it (up to 10 minutes)
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse

from app.core.errors import InvalidRequestError
from app.modules.inference.dependencies import get_gateway_caller, get_inference_service
from app.modules.inference.schemas import (
    GatewayCaller,
    LanguageModelLoadRequest,
    LanguageModelLoadResponse,
    MacMemory,
    ModelSpeedResponse,
    ModelSpeedSummary,
    UsageResponse,
    UsageScope,
)
from app.modules.inference.service import InferenceService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_any_permission, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/inference", tags=["inference"])
gateway_router = APIRouter(prefix="/v1", tags=["gateway"])

InferenceServiceDependency = Annotated[InferenceService, Depends(get_inference_service)]
LanguageModelViewer = Annotated[
    AuthenticatedUser,
    Depends(
        require_any_permission(
            PermissionKey.LANGUAGE_MODELS_USE, PermissionKey.LANGUAGE_MODELS_ADD, PermissionKey.LANGUAGE_MODELS_MANAGE
        )
    ),
]
GatewayCallerDependency = Annotated[GatewayCaller, Depends(get_gateway_caller)]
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


@router.get("/usage", response_model=UsageResponse)
async def get_usage(
    current_user: LanguageModelViewer,
    inference_service: InferenceServiceDependency,
    scope: UsageScope = UsageScope.MINE,
):
    return await inference_service.get_usage(current_user, scope)


@router.get("/memory", response_model=list[MacMemory])
async def get_memory_split(current_user: LanguageModelViewer, inference_service: InferenceServiceDependency):
    return await inference_service.get_memory_split()


@router.get("/speed", response_model=list[ModelSpeedSummary])
async def list_model_speeds(current_user: LanguageModelViewer, inference_service: InferenceServiceDependency):
    return await inference_service.list_model_speeds()


@router.get("/speed/{language_model_id}", response_model=ModelSpeedResponse)
async def get_model_speed(
    language_model_id: uuid.UUID, current_user: LanguageModelViewer, inference_service: InferenceServiceDependency
):
    return await inference_service.get_model_speed(language_model_id)


@gateway_router.get("/models")
async def list_gateway_models(caller: GatewayCallerDependency, inference_service: InferenceServiceDependency):
    return await inference_service.list_gateway_models()


@gateway_router.post("/chat/completions")
async def chat_completions(
    request: Request, caller: GatewayCallerDependency, inference_service: InferenceServiceDependency
):
    """The body is OpenAI's, passed on to exo as it is (only "model" is spelled as the library does)."""
    try:
        body = await request.json()
    except ValueError:
        raise InvalidRequestError("The request body must be JSON, as for OpenAI's chat completions.") from None
    if not isinstance(body, dict):
        raise InvalidRequestError("The request body must be a JSON object, as for OpenAI's chat completions.")
    answer = await inference_service.answer_chat(caller, body)
    return StreamingResponse(
        answer.body,
        status_code=answer.status_code,
        media_type=answer.content_type,
        # Proxies must pass streamed answers on at once, not gather them.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
