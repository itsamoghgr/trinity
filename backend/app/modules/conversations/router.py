"""HTTP endpoints for chats in the portal: only the caller's own, and only with language_models.use.
Endpoints only call ConversationService.

    GET    /api/conversations                  my chats, latest first
    POST   /api/conversations                  start one with a model
    GET    /api/conversations/{id}             one, with its messages
    PATCH  /api/conversations/{id}             rename it, or change its model
    DELETE /api/conversations/{id}             delete it with its messages
    POST   /api/conversations/{id}/messages    send a message; the answer streams back as server-sent events
                                               (OpenAI's chat format) and is saved when it ends
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from app.modules.conversations.dependencies import get_conversation_service
from app.modules.conversations.schemas import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationSummary,
    ConversationUpdateRequest,
    MessageSendRequest,
)
from app.modules.conversations.service import ConversationService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

ConversationServiceDependency = Annotated[ConversationService, Depends(get_conversation_service)]
LanguageModelUser = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.LANGUAGE_MODELS_USE))]


@router.get("", response_model=list[ConversationSummary])
async def list_my_conversations(current_user: LanguageModelUser, conversation_service: ConversationServiceDependency):
    return await conversation_service.list_my_conversations(current_user)


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    request: ConversationCreateRequest,
    current_user: LanguageModelUser,
    conversation_service: ConversationServiceDependency,
):
    return await conversation_service.create_conversation(current_user, request)


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: uuid.UUID, current_user: LanguageModelUser, conversation_service: ConversationServiceDependency
):
    return await conversation_service.get_conversation(current_user, conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationSummary)
async def update_conversation(
    conversation_id: uuid.UUID,
    request: ConversationUpdateRequest,
    current_user: LanguageModelUser,
    conversation_service: ConversationServiceDependency,
):
    return await conversation_service.update_conversation(current_user, conversation_id, request)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, current_user: LanguageModelUser, conversation_service: ConversationServiceDependency
) -> None:
    await conversation_service.delete_conversation(current_user, conversation_id)


@router.post("/{conversation_id}/messages")
async def send_message(
    conversation_id: uuid.UUID,
    request: MessageSendRequest,
    current_user: LanguageModelUser,
    conversation_service: ConversationServiceDependency,
):
    answer = await conversation_service.send_message(current_user, conversation_id, request)
    return StreamingResponse(
        answer.body,
        status_code=answer.status_code,
        media_type=answer.content_type,
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
