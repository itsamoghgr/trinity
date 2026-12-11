"""Database queries for the language models loaded on the Macs. Only InferenceService uses this repository.

exo itself is reached through the nodes service (each Mac's node-agent), not from here.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.modules.inference.models import LanguageModelLoad


class InferenceRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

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

    async def get_load_for_update(self, load_id: uuid.UUID) -> LanguageModelLoad | None:
        return await self.database_session.get(LanguageModelLoad, load_id, with_for_update=True)

    async def find_load_of_model(self, language_model_id: uuid.UUID) -> LanguageModelLoad | None:
        return await self.database_session.scalar(
            select(LanguageModelLoad).where(LanguageModelLoad.language_model_id == language_model_id)
        )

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
