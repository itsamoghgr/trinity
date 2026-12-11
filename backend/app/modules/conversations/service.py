"""Business rules for chats in the portal.

A conversation belongs to one person, and only they can open it (admins cannot). Sending a message saves it,
asks the model through the language model gateway (InferenceService) with the whole conversation so far,
streams the answer back as it comes, and saves the answer when it ends; an answer that was stopped or broke
off is saved as far as it got. Requests are recorded as usage like any other gateway request.

Other modules call this service. They never use this module's repository or models directly.
This module depends on the inference and language models services.
"""

import json
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.modules.conversations.models import Conversation, ConversationMessage
from app.modules.conversations.repository import ConversationRepository
from app.modules.conversations.schemas import (
    ConversationCreateRequest,
    ConversationMessageResponse,
    ConversationResponse,
    ConversationSummary,
    ConversationUpdateRequest,
    MessageRole,
    MessageSendRequest,
)
from app.modules.inference.schemas import GatewayAnswer, GatewayCaller
from app.modules.inference.service import InferenceService
from app.modules.language_models.service import LanguageModelService
from app.modules.users.schemas import AuthenticatedUser

logger = get_logger(__name__)

NEW_CONVERSATION_TITLE = "New chat"
LONGEST_TITLE_FROM_A_MESSAGE = 60
# A conversation is sent to the model whole every time; past this, starting a new one works better.
MAXIMUM_MESSAGES_PER_CONVERSATION = 400


class ConversationService:
    def __init__(
        self,
        conversation_repository: ConversationRepository,
        inference_service: InferenceService,
        language_model_service: LanguageModelService,
    ) -> None:
        self.conversation_repository = conversation_repository
        self.inference_service = inference_service
        self.language_model_service = language_model_service

    async def list_my_conversations(self, current_user: AuthenticatedUser) -> list[ConversationSummary]:
        conversations = await self.conversation_repository.list_conversations_of_user(current_user.id)
        return [self._to_summary(conversation) for conversation in conversations]

    async def create_conversation(
        self, current_user: AuthenticatedUser, request: ConversationCreateRequest
    ) -> ConversationResponse:
        language_model = await self.language_model_service.get_model_summary(request.language_model_id)
        conversation = await self.conversation_repository.add_conversation(
            Conversation(
                user_id=current_user.id,
                title=NEW_CONVERSATION_TITLE,
                language_model_id=language_model.id,
                hugging_face_repository=language_model.hugging_face_repository,
            )
        )
        return ConversationResponse(**self._to_summary(conversation).model_dump(), messages=[])

    async def get_conversation(
        self, current_user: AuthenticatedUser, conversation_id: uuid.UUID
    ) -> ConversationResponse:
        conversation = await self._get_own_conversation(current_user, conversation_id)
        messages = await self.conversation_repository.list_messages(conversation.id)
        return ConversationResponse(
            **self._to_summary(conversation).model_dump(),
            messages=[self._to_message_response(message) for message in messages],
        )

    async def update_conversation(
        self, current_user: AuthenticatedUser, conversation_id: uuid.UUID, request: ConversationUpdateRequest
    ) -> ConversationSummary:
        conversation = await self._get_own_conversation(current_user, conversation_id)
        if request.title is not None:
            conversation.title = request.title
        if request.language_model_id is not None:
            language_model = await self.language_model_service.get_model_summary(request.language_model_id)
            conversation.language_model_id = language_model.id
            conversation.hugging_face_repository = language_model.hugging_face_repository
        await self.conversation_repository.save_conversation(conversation)
        return self._to_summary(conversation)

    async def delete_conversation(self, current_user: AuthenticatedUser, conversation_id: uuid.UUID) -> None:
        conversation = await self._get_own_conversation(current_user, conversation_id)
        await self.conversation_repository.delete_conversation(conversation)

    async def send_message(
        self, current_user: AuthenticatedUser, conversation_id: uuid.UUID, request: MessageSendRequest
    ) -> GatewayAnswer:
        """Saves the message and asks the model; the answer streams back (OpenAI's server-sent events) and is
        saved when it ends. The model may first have to load, which the request waits for."""
        started_at = time.monotonic()
        conversation = await self._get_own_conversation(current_user, conversation_id)
        if conversation.language_model_id is None:
            raise ConflictError(
                f"{conversation.hugging_face_repository} has left the library. Choose another model for this chat."
            )
        messages = await self.conversation_repository.list_messages(conversation.id)
        if len(messages) >= MAXIMUM_MESSAGES_PER_CONVERSATION:
            raise ConflictError("This chat is as long as a chat can be. Start a new one.")

        # A message whose answer failed (the model was busy, say) is not asked twice when sent again.
        last_message = messages[-1] if messages else None
        is_repeated = (
            last_message is not None
            and last_message.role == MessageRole.USER
            and last_message.content == request.content
        )
        if not is_repeated:
            messages.append(
                await self.conversation_repository.add_message(
                    ConversationMessage(
                        conversation_id=conversation.id, role=MessageRole.USER.value, content=request.content
                    )
                )
            )
        if conversation.title == NEW_CONVERSATION_TITLE:
            conversation.title = title_from(request.content)
        conversation.updated_at = datetime.now(UTC)
        await self.conversation_repository.save_conversation(conversation)

        answer = await self.inference_service.answer_chat(
            GatewayCaller(user=current_user),
            {
                "model": conversation.hugging_face_repository,
                "messages": [{"role": message.role, "content": message.content} for message in messages],
                "stream": True,
            },
        )
        if answer.status_code >= 400:
            return answer
        return GatewayAnswer(
            status_code=answer.status_code,
            content_type=answer.content_type,
            body=self._pass_on_and_save(answer.body, conversation.id, started_at),
        )

    async def _pass_on_and_save(
        self, body: AsyncIterator[bytes], conversation_id: uuid.UUID, started_at: float
    ) -> AsyncIterator[bytes]:
        reader = AnswerReader()
        # The first token of any kind (thinking or answer), as the gateway counts it, and the first of the answer.
        time_to_first_token_in_milliseconds = None
        time_to_first_answer_text_in_milliseconds = None
        try:
            async for chunk in body:
                reader.feed(chunk)
                if time_to_first_token_in_milliseconds is None and (reader.pieces or reader.reasoning_pieces):
                    time_to_first_token_in_milliseconds = milliseconds_since(started_at)
                if time_to_first_answer_text_in_milliseconds is None and reader.pieces:
                    time_to_first_answer_text_in_milliseconds = milliseconds_since(started_at)
                yield chunk
        finally:
            text = reader.text()
            reasoning = reader.reasoning()
            thinking_duration_in_milliseconds = None
            if reasoning and time_to_first_token_in_milliseconds is not None:
                # Thinking lasts until the answer starts, or (stopped while thinking) until the end.
                thinking_ended_at = time_to_first_answer_text_in_milliseconds or milliseconds_since(started_at)
                thinking_duration_in_milliseconds = thinking_ended_at - time_to_first_token_in_milliseconds
            if text or reasoning:
                try:
                    await self.conversation_repository.add_answer(
                        ConversationMessage(
                            conversation_id=conversation_id,
                            role=MessageRole.ASSISTANT.value,
                            content=text,
                            is_complete=reader.is_finished,
                            reasoning=reasoning or None,
                            thinking_duration_in_milliseconds=thinking_duration_in_milliseconds,
                            prompt_tokens=reader.usage.get("prompt_tokens"),
                            completion_tokens=reader.usage.get("completion_tokens"),
                            time_to_first_token_in_milliseconds=time_to_first_token_in_milliseconds,
                            duration_in_milliseconds=milliseconds_since(started_at),
                        )
                    )
                except Exception:
                    logger.exception("conversations.answer_not_saved", conversation_id=str(conversation_id))

    async def _get_own_conversation(self, current_user: AuthenticatedUser, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self.conversation_repository.get_conversation(conversation_id)
        # Someone else's chat looks the same as a missing one, for admins too.
        if conversation is None or conversation.user_id != current_user.id:
            raise NotFoundError("Chat not found.")
        return conversation

    @staticmethod
    def _to_summary(conversation: Conversation) -> ConversationSummary:
        return ConversationSummary(
            id=conversation.id,
            title=conversation.title,
            language_model_id=conversation.language_model_id,
            hugging_face_repository=conversation.hugging_face_repository,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )

    @staticmethod
    def _to_message_response(message: ConversationMessage) -> ConversationMessageResponse:
        return ConversationMessageResponse(
            id=message.id,
            role=MessageRole(message.role),
            content=message.content,
            is_complete=message.is_complete,
            created_at=message.created_at,
            reasoning=message.reasoning,
            thinking_duration_in_milliseconds=message.thinking_duration_in_milliseconds,
            prompt_tokens=message.prompt_tokens,
            completion_tokens=message.completion_tokens,
            time_to_first_token_in_milliseconds=message.time_to_first_token_in_milliseconds,
            duration_in_milliseconds=message.duration_in_milliseconds,
            tokens_per_second=tokens_per_second(message),
        )


def milliseconds_since(started_at: float) -> int:
    return int((time.monotonic() - started_at) * 1000)


def tokens_per_second(message: ConversationMessage) -> float | None:
    """Answer tokens per second after the first one; None when that was not measured."""
    if (
        message.completion_tokens is None
        or message.time_to_first_token_in_milliseconds is None
        or message.duration_in_milliseconds is None
    ):
        return None
    writing_milliseconds = message.duration_in_milliseconds - message.time_to_first_token_in_milliseconds
    if writing_milliseconds <= 0:
        return None
    return round(message.completion_tokens / (writing_milliseconds / 1000), 1)


def title_from(message: str) -> str:
    """The first line of the first message, cut at a word, as the chat's title."""
    first_line = message.strip().splitlines()[0].strip()
    if len(first_line) <= LONGEST_TITLE_FROM_A_MESSAGE:
        return first_line
    return first_line[:LONGEST_TITLE_FROM_A_MESSAGE].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


class AnswerReader:
    """Gathers the answer's text from OpenAI's server-sent events as they pass ("data: {...}" lines, each with
    a piece in choices[0].delta.content), the model's thinking before it (choices[0].delta.reasoning_content),
    whether the answer reached its end, and its token counts ("usage", in the last event)."""

    def __init__(self) -> None:
        self.buffer = b""
        self.pieces: list[str] = []
        self.reasoning_pieces: list[str] = []
        self.is_finished = False
        self.usage: dict[str, int] = {}

    def feed(self, chunk: bytes) -> None:
        self.buffer += chunk
        *lines, self.buffer = self.buffer.split(b"\n")
        for line in lines:
            self._read_line(line.strip())

    def text(self) -> str:
        self._read_line(self.buffer.strip())
        self.buffer = b""
        return "".join(self.pieces).strip()

    def reasoning(self) -> str:
        """The thinking so far; call text() first, which reads what is left in the buffer."""
        return "".join(self.reasoning_pieces).strip()

    def _read_line(self, line: bytes) -> None:
        if not line.startswith(b"data:"):
            return
        data = line.removeprefix(b"data:").strip()
        if data == b"[DONE]":
            self.is_finished = True
            return
        try:
            event = json.loads(data)
            choice = (event.get("choices") or [{}])[0]
        except (ValueError, AttributeError, IndexError):
            return
        usage = event.get("usage")
        if isinstance(usage, dict):
            self.usage = {key: value for key, value in usage.items() if isinstance(value, int)}
        delta = choice.get("delta") or {}
        reasoning = delta.get("reasoning_content")
        if isinstance(reasoning, str) and reasoning:
            self.reasoning_pieces.append(reasoning)
        content = delta.get("content")
        if isinstance(content, str):
            self.pieces.append(content)
        if choice.get("finish_reason"):
            self.is_finished = True
