"""Database tables for chats in the portal. Only this module uses them."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAndUpdatedAtColumns


class Conversation(CreatedAndUpdatedAtColumns, Base):
    """One person's chat with a model. Only its owner can read it."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # From the first message, until the owner renames it.
    title: Mapped[str]
    # The model it talks to. None once the model left the library; hugging_face_repository still says which.
    language_model_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("language_models.id", ondelete="SET NULL")
    )
    hugging_face_repository: Mapped[str]


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (CheckConstraint("role IN ('user', 'assistant')", name="role_allowed_values"),)
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    # "user": what the person wrote; "assistant": the model's answer.
    role: Mapped[str]
    content: Mapped[str]
    # False for an answer that was stopped, or broke off, before the end.
    is_complete: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
