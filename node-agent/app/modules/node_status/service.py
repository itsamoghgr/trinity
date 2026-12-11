"""This Mac's capacity, and the heartbeat that tells the backend the Mac is alive.

The heartbeat also carries how exo is doing, and its answer says whether this Mac runs language models,
which InferenceEngineService then follows.
"""

import asyncio

import httpx

from app.core.configuration import AGENT_VERSION
from app.core.logging import get_logger
from app.modules.inference_engine.schemas import InferenceEngineStatusResponse
from app.modules.inference_engine.service import InferenceEngineService
from app.modules.node_status.repository import BYTES_PER_GIGABYTE, NodeStatusRepository
from app.modules.node_status.schemas import NodeStatusResponse

logger = get_logger(__name__)


class NodeStatusService:
    def __init__(
        self,
        node_status_repository: NodeStatusRepository,
        inference_engine_service: InferenceEngineService,
        heartbeat_interval_in_seconds: int,
    ) -> None:
        self.node_status_repository = node_status_repository
        self.inference_engine_service = inference_engine_service
        self.heartbeat_interval_in_seconds = heartbeat_interval_in_seconds

    def get_status(self) -> NodeStatusResponse:
        return NodeStatusResponse(
            total_cpu_cores=self.node_status_repository.read_cpu_cores(),
            total_memory_in_gigabytes=self.node_status_repository.read_memory_in_bytes() // BYTES_PER_GIGABYTE,
            total_disk_in_gigabytes=self.node_status_repository.read_disk_in_bytes() // BYTES_PER_GIGABYTE,
            agent_version=AGENT_VERSION,
            address=self.node_status_repository.find_own_address(),
            instance_network=self.node_status_repository.read_instance_network(),
            thunderbolt_address=self.node_status_repository.find_thunderbolt_address(),
        )

    async def send_heartbeats_forever(self) -> None:
        """Runs for as long as the node-agent does. A failed heartbeat is logged and retried next time."""
        was_failing = False
        while True:
            try:
                report = self.get_status()
                report.inference_engine = await self._get_inference_engine_status()
                answer = await self.node_status_repository.send_heartbeat(report.model_dump(mode="json"))
                if was_failing:
                    logger.info("heartbeat.backend_reachable_again")
                was_failing = False
            except httpx.HTTPError as error:
                if not was_failing:
                    logger.warning("heartbeat.backend_unreachable", error=str(error))
                was_failing = True
            else:
                # An older backend does not say; exo is then left as it is.
                if isinstance(answer.get("runs_language_models"), bool):
                    await self._follow_language_model_switch(answer["runs_language_models"])
            await asyncio.sleep(self.heartbeat_interval_in_seconds)

    # Whatever goes wrong with exo, the heartbeats go on: without them the Mac would count as offline.

    async def _get_inference_engine_status(self) -> InferenceEngineStatusResponse | None:
        try:
            return await self.inference_engine_service.get_status()
        except Exception:
            logger.exception("heartbeat.inference_engine_status_failed")
            return None

    async def _follow_language_model_switch(self, runs_language_models: bool) -> None:
        try:
            await self.inference_engine_service.follow_switch(runs_language_models)
        except Exception:
            logger.exception("heartbeat.inference_engine_switch_failed")
