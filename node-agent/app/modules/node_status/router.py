"""HTTP endpoint for this Mac's capacity. Endpoints only call NodeStatusService."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.authentication import require_agent_token
from app.modules.node_status.dependencies import get_node_status_service
from app.modules.node_status.schemas import NodeStatusResponse
from app.modules.node_status.service import NodeStatusService

router = APIRouter(tags=["node_status"], dependencies=[Depends(require_agent_token)])


@router.get("/status", response_model=NodeStatusResponse)
def get_status(node_status_service: Annotated[NodeStatusService, Depends(get_node_status_service)]):
    return node_status_service.get_status()
