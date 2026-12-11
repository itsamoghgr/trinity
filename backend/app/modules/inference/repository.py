"""Database queries for the language models loaded on the Macs and the requests to them. Only InferenceService
uses this repository.

exo itself is reached through the nodes service (each Mac's node-agent), not from here.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import and_, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ConflictError
from app.modules.inference.models import LanguageModelLoad, LanguageModelRequest


class InferenceRepository:
    def __init__(self, database_session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.database_session = database_session
        self.session_factory = session_factory

    async def list_loads(self) -> list[LanguageModelLoad]:
        return list(
            await self.database_session.scalars(select(LanguageModelLoad).order_by(LanguageModelLoad.loaded_at))
        )

    async def list_loads_for_update(self) -> list[LanguageModelLoad]:
        """Locked until the job's transaction ends, so a check and an unload by hand do not both give memory back."""
        return list(
            await self.database_session.scalars(
                select(LanguageModelLoad).order_by(LanguageModelLoad.loaded_at).with_for_update()
            )
        )

    async def list_loading_loads_for_update(self) -> list[LanguageModelLoad]:
        """The loads exo is still reading into memory. Ones another request is checking right now are skipped,
        so several open Models pages do not queue up behind each other."""
        return list(
            await self.database_session.scalars(
                select(LanguageModelLoad)
                .where(LanguageModelLoad.state == "loading")
                .order_by(LanguageModelLoad.loaded_at)
                .with_for_update(skip_locked=True)
            )
        )

    async def get_load_for_update(self, load_id: uuid.UUID) -> LanguageModelLoad | None:
        return await self.database_session.get(
            LanguageModelLoad, load_id, with_for_update=True, populate_existing=True
        )

    async def find_load_of_model(self, language_model_id: uuid.UUID) -> LanguageModelLoad | None:
        return await self.database_session.scalar(
            select(LanguageModelLoad)
            .where(LanguageModelLoad.language_model_id == language_model_id)
            .execution_options(populate_existing=True)
        )

    async def lock_model_for_loading(self, language_model_id: uuid.UUID) -> None:
        """Until the transaction ends, nobody else can start loading this model: two requests for an unloaded
        model load it once, and the second finds the first one's load."""
        await self.database_session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(str(language_model_id), 0)))
        )

    async def commit(self) -> None:
        """Ends the request's transaction early. Only for the gateway, which then waits for minutes: a load it
        started must be visible to everyone, and the Macs' rows unlocked, while it waits."""
        await self.database_session.commit()

    async def add_load(self, load: LanguageModelLoad) -> LanguageModelLoad:
        self.database_session.add(load)
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError("This model is already loaded.") from error
        return load

    async def save_load(self, load: LanguageModelLoad) -> LanguageModelLoad:
        await self.database_session.flush()
        return load

    async def delete_load(self, load: LanguageModelLoad) -> None:
        await self.database_session.delete(load)
        await self.database_session.flush()

    async def record_request(self, language_model_request: LanguageModelRequest) -> None:
        """In a session of its own: a streamed answer ends after the request's own session has closed."""
        async with self.session_factory() as session:
            session.add(language_model_request)
            await session.commit()

    async def sum_requests(
        self, since: datetime, user_id: uuid.UUID | None, group_by: str
    ) -> list[tuple[Any, int, int, int]]:
        """(group, requests, prompt tokens, completion tokens) since then, for one person or everyone.
        group_by: "day", "model" or "person"."""
        group = {
            "day": func.date_trunc("day", LanguageModelRequest.created_at),
            "model": LanguageModelRequest.hugging_face_repository,
            "person": LanguageModelRequest.user_id,
        }[group_by]
        query = (
            select(
                group,
                func.count(),
                func.coalesce(func.sum(LanguageModelRequest.prompt_tokens), 0),
                func.coalesce(func.sum(LanguageModelRequest.completion_tokens), 0),
            )
            .where(LanguageModelRequest.created_at >= since)
            .group_by(group)
            .order_by(group)
        )
        if user_id is not None:
            query = query.where(LanguageModelRequest.user_id == user_id)
        return [tuple(row) for row in await self.database_session.execute(query)]

    async def sum_speed(
        self, since: datetime, language_model_id: uuid.UUID | None, group_by: str
    ) -> list[tuple[Any, int, int, int, int, int, int | None]]:
        """(group, requests, prompt tokens, completion tokens, measured completion tokens, milliseconds spent
        writing the measured answers, median time to first token) since then, everyone's requests together.
        group_by: "model" or "day".

        Measured answers are the ones the speed comes from: streamed answers that got to their first token.
        """
        request = LanguageModelRequest
        is_measured = and_(
            request.time_to_first_token_in_milliseconds.is_not(None),
            request.completion_tokens.is_not(None),
            request.duration_in_milliseconds > request.time_to_first_token_in_milliseconds,
        )
        writing_milliseconds = request.duration_in_milliseconds - request.time_to_first_token_in_milliseconds
        group = {
            "model": request.language_model_id,
            "day": func.date_trunc("day", request.created_at),
        }[group_by]
        query = (
            select(
                group,
                func.count(),
                func.coalesce(func.sum(request.prompt_tokens), 0),
                func.coalesce(func.sum(request.completion_tokens), 0),
                func.coalesce(func.sum(case((is_measured, request.completion_tokens), else_=0)), 0),
                func.coalesce(func.sum(case((is_measured, writing_milliseconds), else_=0)), 0),
                func.percentile_disc(0.5).within_group(request.time_to_first_token_in_milliseconds),
            )
            .where(request.created_at >= since, request.language_model_id.is_not(None))
            .group_by(group)
            .order_by(group)
        )
        if language_model_id is not None:
            query = query.where(request.language_model_id == language_model_id)
        return [tuple(row) for row in await self.database_session.execute(query)]
