"""Builds the node status repository and service."""

from functools import lru_cache

from app.core.configuration import get_settings
from app.modules.inference_engine.dependencies import get_inference_engine_service
from app.modules.node_status.repository import NodeStatusRepository
from app.modules.node_status.service import NodeStatusService


@lru_cache
def get_node_status_service() -> NodeStatusService:
    settings = get_settings()
    return NodeStatusService(
        NodeStatusRepository(settings), get_inference_engine_service(), settings.heartbeat_interval_in_seconds
    )
