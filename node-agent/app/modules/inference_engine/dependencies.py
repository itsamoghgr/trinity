"""Builds the inference engine repository and service. One service for the whole node-agent: it keeps
what the portal last said about language models on this Mac (the heartbeat and the endpoints share it)."""

from functools import lru_cache

from app.core.configuration import get_settings
from app.modules.inference_engine.repository import InferenceEngineRepository
from app.modules.inference_engine.service import InferenceEngineService


@lru_cache
def get_inference_engine_service() -> InferenceEngineService:
    return InferenceEngineService(InferenceEngineRepository(get_settings()))
