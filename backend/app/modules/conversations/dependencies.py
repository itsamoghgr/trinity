"""Builds the conversations repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import DatabaseSession, get_session_factory
from app.modules.conversations.repository import ConversationRepository
from app.modules.conversations.service import ConversationService
from app.modules.inference.dependencies import get_inference_service
from app.modules.inference.service import InferenceService
from app.modules.language_models.dependencies import get_language_model_service
from app.modules.language_models.service import LanguageModelService


def get_conversation_repository(
    database_session: DatabaseSession,
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> ConversationRepository:
    return ConversationRepository(database_session, session_factory)


def get_conversation_service(
    conversation_repository: Annotated[ConversationRepository, Depends(get_conversation_repository)],
    inference_service: Annotated[InferenceService, Depends(get_inference_service)],
    language_model_service: Annotated[LanguageModelService, Depends(get_language_model_service)],
) -> ConversationService:
    return ConversationService(conversation_repository, inference_service, language_model_service)
