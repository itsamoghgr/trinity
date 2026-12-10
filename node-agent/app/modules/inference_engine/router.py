"""HTTP endpoints for exo on this Mac. Endpoints only call InferenceEngineService.

    GET  /inference-engine/status         how exo is doing here, and its id for this Mac
    POST /inference-engine/restart        restarts exo (the portal's Restart exo); unloads every model on it
    ANY  /inference-engine/exo/{path}     passed on to exo's own API on this Mac, answers streamed back
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.core.authentication import require_agent_token
from app.modules.inference_engine.dependencies import get_inference_engine_service
from app.modules.inference_engine.schemas import InferenceEngineStatusResponse
from app.modules.inference_engine.service import InferenceEngineService

router = APIRouter(prefix="/inference-engine", tags=["inference_engine"], dependencies=[Depends(require_agent_token)])

InferenceEngineServiceDependency = Annotated[InferenceEngineService, Depends(get_inference_engine_service)]


@router.get("/status", response_model=InferenceEngineStatusResponse)
async def get_status(inference_engine_service: InferenceEngineServiceDependency):
    return await inference_engine_service.get_status()


@router.post("/restart", response_model=InferenceEngineStatusResponse)
async def restart(inference_engine_service: InferenceEngineServiceDependency):
    return await inference_engine_service.restart()


@router.api_route("/exo/{exo_path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def forward_to_exo(exo_path: str, request: Request, inference_engine_service: InferenceEngineServiceDependency):
    forwarded_response = await inference_engine_service.forward_to_exo(
        request.method, exo_path, request.url.query, dict(request.headers), await request.body()
    )
    return StreamingResponse(
        forwarded_response.body, status_code=forwarded_response.status_code, headers=forwarded_response.headers
    )
