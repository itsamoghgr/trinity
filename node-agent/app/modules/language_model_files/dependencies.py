"""Builds the language model files repository and service. One service for the whole node-agent: it keeps
the download under way (the loop and the endpoints share it)."""

from functools import lru_cache

from app.core.configuration import get_settings
from app.modules.language_model_files.repository import LanguageModelFilesRepository
from app.modules.language_model_files.service import LanguageModelFilesService


@lru_cache
def get_language_model_files_service() -> LanguageModelFilesService:
    settings = get_settings()
    return LanguageModelFilesService(
        LanguageModelFilesRepository(settings), settings.agent_token, settings.language_model_files_interval_in_seconds
    )
