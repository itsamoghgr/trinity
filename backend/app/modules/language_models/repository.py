"""Database queries for the language model library, and the calls to the Hugging Face API.

Only LanguageModelService uses this repository.
"""

import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ExternalServiceError
from app.modules.language_models.models import LanguageModel, LanguageModelCopy

HUGGING_FACE_URL = "https://huggingface.co"
HUGGING_FACE_REQUEST_TIMEOUT_IN_SECONDS = 20
# Hugging Face answers 401 for a repository that does not exist (it does not say which, so private
# repositories stay secret), and 401 or 403 for a gated file whose terms the token's account has not accepted.
NO_ACCESS_STATUS_CODES = {401, 403, 404}


class LanguageModelRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    # ── Database ────────────────────────────────────────────────────────────

    async def list_models(self) -> list[LanguageModel]:
        result = await self.database_session.scalars(
            select(LanguageModel).order_by(LanguageModel.hugging_face_repository)
        )
        return list(result)

    async def get_model(self, model_id: uuid.UUID) -> LanguageModel | None:
        return await self.database_session.get(LanguageModel, model_id)

    async def find_model_by_repository(self, hugging_face_repository: str) -> LanguageModel | None:
        """Pass the name as Hugging Face spells it (its "id"): it is stored that way."""
        return await self.database_session.scalar(
            select(LanguageModel).where(LanguageModel.hugging_face_repository == hugging_face_repository)
        )

    async def add_model(self, language_model: LanguageModel) -> LanguageModel:
        self.database_session.add(language_model)
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError(f"{language_model.hugging_face_repository} is already in the library.") from error
        return language_model

    async def save_model(self, language_model: LanguageModel) -> LanguageModel:
        await self.database_session.flush()
        return language_model

    async def delete_model(self, language_model: LanguageModel) -> None:
        await self.database_session.delete(language_model)
        await self.database_session.flush()

    # ── Copies on the Macs ──────────────────────────────────────────────────

    async def list_copies(self) -> list[LanguageModelCopy]:
        return list(await self.database_session.scalars(select(LanguageModelCopy)))

    async def list_copies_of_model(self, language_model_id: uuid.UUID) -> list[LanguageModelCopy]:
        return list(
            await self.database_session.scalars(
                select(LanguageModelCopy).where(LanguageModelCopy.language_model_id == language_model_id)
            )
        )

    async def list_copies_on_node_for_update(self, node_id: uuid.UUID) -> list[LanguageModelCopy]:
        """Locked until the request ends, so a plan and a report for the same Mac do not mix."""
        return list(
            await self.database_session.scalars(
                select(LanguageModelCopy).where(LanguageModelCopy.node_id == node_id).with_for_update()
            )
        )

    async def add_copy(self, copy: LanguageModelCopy) -> LanguageModelCopy:
        self.database_session.add(copy)
        await self.database_session.flush()
        return copy

    async def save_copy(self, copy: LanguageModelCopy) -> LanguageModelCopy:
        await self.database_session.flush()
        return copy

    # ── Hugging Face ────────────────────────────────────────────────────────

    # hugging_face_token: Trinity's token (Settings › System), for gated models; None for public models only.

    async def fetch_hugging_face_model_information(
        self, hugging_face_repository: str, hugging_face_token: str | None
    ) -> dict[str, Any] | None:
        """The model's page data, with every file's size. None when it does not exist or is private."""
        return await self._get_from_hugging_face(
            f"/api/models/{hugging_face_repository}", {"blobs": "true"}, hugging_face_token
        )

    async def search_hugging_face_models(
        self, search_text: str, result_limit: int, hugging_face_token: str | None
    ) -> list[dict[str, Any]]:
        """MLX models whose name matches, most downloaded first, with what the search list shows of each."""
        query = [
            ("search", search_text),
            ("filter", "mlx"),
            ("sort", "downloads"),
            ("direction", "-1"),
            ("limit", str(result_limit)),
            *[("expand[]", field) for field in ("downloads", "likes", "lastModified", "gated", "pipeline_tag", "tags")],
        ]
        results = await self._get_from_hugging_face("/api/models", query, hugging_face_token)
        return [result for result in results or [] if isinstance(result, dict)]

    async def fetch_hugging_face_json_file(
        self, hugging_face_repository: str, revision: str, file_name: str, hugging_face_token: str | None
    ) -> dict[str, Any] | None:
        """One JSON file of the model at that revision. None when it is missing or gated without access."""
        return await self._get_from_hugging_face(
            f"/{hugging_face_repository}/resolve/{revision}/{file_name}", {}, hugging_face_token
        )

    async def fetch_hugging_face_text_file(
        self, hugging_face_repository: str, revision: str, file_name: str, hugging_face_token: str | None
    ) -> str | None:
        """One text file of the model at that revision, such as chat_template.jinja. None when it is missing."""
        return await self._get_from_hugging_face(
            f"/{hugging_face_repository}/resolve/{revision}/{file_name}", {}, hugging_face_token, is_json=False
        )

    async def _get_from_hugging_face(
        self,
        path: str,
        query: dict[str, str] | list[tuple[str, str]],
        hugging_face_token: str | None,
        is_json: bool = True,
    ) -> Any:
        headers = {}
        if hugging_face_token:
            headers["Authorization"] = f"Bearer {hugging_face_token}"
        try:
            async with httpx.AsyncClient(
                base_url=HUGGING_FACE_URL, timeout=HUGGING_FACE_REQUEST_TIMEOUT_IN_SECONDS, follow_redirects=True
            ) as client:
                response = await client.get(path, params=query, headers=headers)
        except httpx.HTTPError as error:
            raise ExternalServiceError(f"Could not reach Hugging Face: {error}") from error

        if response.status_code in NO_ACCESS_STATUS_CODES:
            return None
        if not response.is_success:
            raise ExternalServiceError(f"Hugging Face refused the request ({response.status_code}). Try again later.")
        if not is_json:
            return response.text
        try:
            return response.json()
        except ValueError as error:
            raise ExternalServiceError(f"Hugging Face sent something that is not JSON for {path}.") from error
