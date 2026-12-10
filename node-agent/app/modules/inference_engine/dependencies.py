"""Builds the inference engine repository and service."""

from functools import lru_cache

from app.core.configuration import get_settings
from app.modules.inference_engine.repository import InferenceEngineRepository
from app.modules.inference_engine.service import InferenceEngineService


@lru_cache
def get_inference_engine_service() -> InferenceEngineService:
    settings = get_settings()
    return InferenceEngineService(InferenceEngineRepository(settings), settings.runs_language_models)
