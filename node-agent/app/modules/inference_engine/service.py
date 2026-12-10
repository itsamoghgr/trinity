"""Business rules for exo, the engine that runs language models on this Mac.

Whether this Mac runs language models is switched in the portal (Admin › Macs). The backend says so in
every heartbeat answer; follow_switch then starts or stops exo to match, and keeps exo's settings and the
Hugging Face token current. Until the first heartbeat answer the node-agent leaves exo as it is.

The backend reaches exo only through here, with this Mac's agent token: exo's own API has no login.
"""

import time

import httpx

from app.core.errors import ConflictError, InferenceEngineError
from app.core.logging import get_logger
from app.modules.inference_engine.repository import ForwardedResponse, InferenceEngineRepository
from app.modules.inference_engine.schemas import (
    InferenceEngineSettings,
    InferenceEngineState,
    InferenceEngineStatusResponse,
)

logger = get_logger(__name__)

# exo with a big cluster can take a while to answer after it starts; after this long it counts as failed.
STARTING_TIME_IN_SECONDS = 180
# How often exo's settings and the Hugging Face token are fetched again while exo runs, so a token
# changed in the portal reaches this Mac within minutes.
SETTINGS_REFRESH_INTERVAL_IN_SECONDS = 5 * 60

SWITCHED_OFF_MESSAGE = "Language models are switched off for this Mac. An admin switches them on in Admin › Macs."
NOT_INSTALLED_MESSAGE = "exo is not installed on this Mac. Run setup/setup-mac.sh node on it again."
NOT_ANSWERING_MESSAGE = "exo does not answer. See ~/.trinity/logs/exo.log on this Mac, or restart exo in the portal."


class InferenceEngineService:
    def __init__(self, inference_engine_repository: InferenceEngineRepository) -> None:
        self.inference_engine_repository = inference_engine_repository
        # What the portal wants, from the last heartbeat answer. None until the first answer.
        self.runs_language_models: bool | None = None
        # When exo was last started (time.monotonic), to tell "starting" from "failed".
        self.started_at: float | None = None
        self.settings_fetched_at: float | None = None
        # The last thing that went wrong while following the switch, shown until it works again.
        self.problem: str | None = None

    async def get_status(self) -> InferenceEngineStatusResponse:
        """How exo is doing. Sent in every heartbeat."""
        version = self.inference_engine_repository.find_installed_version()
        if version is None:
            return InferenceEngineStatusResponse(
                state=InferenceEngineState.NOT_INSTALLED,
                problem=NOT_INSTALLED_MESSAGE if self.runs_language_models else None,
            )
        if self.runs_language_models is False:
            # exo is stopped right after the heartbeat that brought the switch, if it still ran.
            return InferenceEngineStatusResponse(state=InferenceEngineState.OFF, version=version, problem=self.problem)

        exo_node_id = await self.inference_engine_repository.get_exo_node_id()
        if self.runs_language_models is None:
            # Before the first heartbeat answer: exo is left as it is, so say only whether it answers.
            state = InferenceEngineState.RUNNING if exo_node_id is not None else InferenceEngineState.OFF
            return InferenceEngineStatusResponse(state=state, version=version, exo_node_id=exo_node_id)
        if exo_node_id is not None:
            return InferenceEngineStatusResponse(
                state=InferenceEngineState.RUNNING, version=version, exo_node_id=exo_node_id
            )
        if self.problem is None and self.started_at is not None:
            if time.monotonic() - self.started_at < STARTING_TIME_IN_SECONDS:
                return InferenceEngineStatusResponse(state=InferenceEngineState.STARTING, version=version)
        return InferenceEngineStatusResponse(
            state=InferenceEngineState.FAILED, version=version, problem=self.problem or NOT_ANSWERING_MESSAGE
        )

    async def follow_switch(self, runs_language_models: bool) -> None:
        """Called with every heartbeat answer: starts or stops exo to match the portal's switch."""
        was_switched_on = self.runs_language_models
        self.runs_language_models = runs_language_models
        if runs_language_models != was_switched_on:
            logger.info("inference_engine.switched", runs_language_models=runs_language_models)
            self.problem = None
        try:
            if runs_language_models:
                await self._keep_running()
            else:
                await self._keep_stopped()
        except (InferenceEngineError, httpx.HTTPError, OSError) as error:
            message = error.message if isinstance(error, InferenceEngineError) else str(error)
            if message != self.problem:
                logger.warning("inference_engine.follow_switch_failed", error=message)
            self.problem = message
        else:
            self.problem = None

    async def restart(self) -> InferenceEngineStatusResponse:
        """Restarts exo, for example after it stopped answering. Every model loaded on it is unloaded."""
        if not self.runs_language_models:
            raise ConflictError(SWITCHED_OFF_MESSAGE)
        if self.inference_engine_repository.find_installed_version() is None:
            raise InferenceEngineError(NOT_INSTALLED_MESSAGE)
        await self._fetch_settings()
        if await self.inference_engine_repository.is_loaded():
            await self.inference_engine_repository.restart()
        else:
            await self.inference_engine_repository.load()
        logger.info("inference_engine.restarted")
        self.started_at = time.monotonic()
        self.problem = None
        return await self.get_status()

    async def forward_to_exo(
        self, method: str, path: str, query: str, headers: dict[str, str], body: bytes
    ) -> ForwardedResponse:
        if self.runs_language_models is False:
            raise InferenceEngineError(SWITCHED_OFF_MESSAGE)
        return await self.inference_engine_repository.forward(method, path, query, headers, body)

    # ── Following the switch ────────────────────────────────────────────────

    async def _keep_running(self) -> None:
        if self.inference_engine_repository.find_installed_version() is None:
            return
        is_loaded = await self.inference_engine_repository.is_loaded()
        settings_are_due = (
            self.settings_fetched_at is None
            or time.monotonic() - self.settings_fetched_at >= SETTINGS_REFRESH_INTERVAL_IN_SECONDS
        )
        settings_changed = False
        if not is_loaded or settings_are_due:
            settings_changed = await self._fetch_settings()
        if not is_loaded:
            await self.inference_engine_repository.load()
            logger.info("inference_engine.started")
            self.started_at = time.monotonic()
        elif settings_changed:
            # Only the cluster key restarts exo; a new Hugging Face token is read at the next download.
            await self.inference_engine_repository.restart()
            logger.info("inference_engine.restarted_with_new_settings")
            self.started_at = time.monotonic()
        elif self.started_at is None:
            # exo was already running when the node-agent started (after an update, for example).
            self.started_at = time.monotonic()

    async def _keep_stopped(self) -> None:
        self.started_at = None
        if await self.inference_engine_repository.is_loaded():
            await self.inference_engine_repository.unload()
            logger.info("inference_engine.stopped")

    async def _fetch_settings(self) -> bool:
        """Gets exo's settings and the Hugging Face token from the backend and writes them for exo.
        Returns whether exo's settings file changed."""
        settings = InferenceEngineSettings.model_validate(
            await self.inference_engine_repository.fetch_settings_from_backend()
        )
        settings_changed = self.inference_engine_repository.write_settings_file(settings.cluster_key)
        self.inference_engine_repository.write_hugging_face_token(settings.hugging_face_token)
        self.settings_fetched_at = time.monotonic()
        return settings_changed
