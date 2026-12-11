"""Request and response shapes for chats in the portal."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# About 25 pages of text; longer belongs in a file, not a chat message.
MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100_000)]


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class ConversationCreateRequest(BaseModel):
    language_model_id: uuid.UUID


class ConversationUpdateRequest(BaseModel):
    title: Title | None = None
    # Carry on the conversation with another model.
    language_model_id: uuid.UUID | None = None


class MessageSendRequest(BaseModel):
    content: MessageText


class ConversationSummary(BaseModel):
    id: uuid.UUID
    title: str
    language_model_id: uuid.UUID | None
    hugging_face_repository: str
    created_at: datetime
    updated_at: datetime


class ConversationMessageResponse(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    is_complete: bool
    created_at: datetime


class ConversationResponse(ConversationSummary):
    messages: list[ConversationMessageResponse]
