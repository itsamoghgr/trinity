"""Database queries for chats in the portal. Only ConversationService uses this repository."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.conversations.models import Conversation, ConversationMessage


class ConversationRepository:
    def __init__(self, database_session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.database_session = database_session
        self.session_factory = session_factory

    async def list_conversations_of_user(self, user_id: uuid.UUID) -> list[Conversation]:
        return list(
            await self.database_session.scalars(
                select(Conversation).where(Conversation.user_id == user_id).order_by(Conversation.updated_at.desc())
            )
        )

    async def get_conversation(self, conversation_id: uuid.UUID) -> Conversation | None:
        return await self.database_session.get(Conversation, conversation_id)

    async def list_messages(self, conversation_id: uuid.UUID) -> list[ConversationMessage]:
        return list(
            await self.database_session.scalars(
                select(ConversationMessage)
                .where(ConversationMessage.conversation_id == conversation_id)
                .order_by(ConversationMessage.created_at, ConversationMessage.id)
            )
        )

    async def count_messages(self, conversation_id: uuid.UUID) -> int:
        return (
            await self.database_session.scalar(
                select(func.count()).where(ConversationMessage.conversation_id == conversation_id)
            )
            or 0
        )

    async def add_conversation(self, conversation: Conversation) -> Conversation:
        self.database_session.add(conversation)
        await self.database_session.flush()
        return conversation

    async def save_conversation(self, conversation: Conversation) -> Conversation:
        await self.database_session.flush()
        return conversation

    async def delete_conversation(self, conversation: Conversation) -> None:
        await self.database_session.delete(conversation)
        await self.database_session.flush()

    async def add_message(self, message: ConversationMessage) -> ConversationMessage:
        self.database_session.add(message)
        await self.database_session.flush()
        return message

    async def delete_message(self, message: ConversationMessage) -> None:
        await self.database_session.delete(message)
        await self.database_session.flush()

    async def add_answer(self, message: ConversationMessage) -> None:
        """In a session of its own: the answer ends streaming after the request's own session has closed."""
        async with self.session_factory() as session:
            session.add(message)
            # The time the answer ended (clock_timestamp), not when its transaction began (now()).
            await session.execute(
                update(Conversation)
                .where(Conversation.id == message.conversation_id)
                .values(updated_at=func.clock_timestamp())
            )
            await session.commit()
