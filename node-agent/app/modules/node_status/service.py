"""This Mac's capacity, and the heartbeat that tells the backend the Mac is alive."""

import asyncio

import httpx

from app.core.configuration import AGENT_VERSION
from app.core.logging import get_logger
from app.modules.node_status.repository import BYTES_PER_GIGABYTE, NodeStatusRepository
from app.modules.node_status.schemas import NodeStatusResponse

logger = get_logger(__name__)


class NodeStatusService:
    def __init__(self, node_status_repository: NodeStatusRepository, heartbeat_interval_in_seconds: int) -> None:
        self.node_status_repository = node_status_repository
        self.heartbeat_interval_in_seconds = heartbeat_interval_in_seconds

    def get_status(self) -> NodeStatusResponse:
        return NodeStatusResponse(
            total_cpu_cores=self.node_status_repository.read_cpu_cores(),
            total_memory_in_gigabytes=self.node_status_repository.read_memory_in_bytes() // BYTES_PER_GIGABYTE,
            total_disk_in_gigabytes=self.node_status_repository.read_disk_in_bytes() // BYTES_PER_GIGABYTE,
            agent_version=AGENT_VERSION,
            address=self.node_status_repository.find_own_address(),
            instance_network=self.node_status_repository.read_instance_network(),
        )

    async def send_heartbeats_forever(self) -> None:
        """Runs for as long as the node-agent does. A failed heartbeat is logged and retried next time."""
        was_failing = False
        while True:
            try:
                await self.node_status_repository.send_heartbeat(self.get_status().model_dump())
                if was_failing:
                    logger.info("heartbeat.backend_reachable_again")
                was_failing = False
            except httpx.HTTPError as error:
                if not was_failing:
                    logger.warning("heartbeat.backend_unreachable", error=str(error))
                was_failing = True
            await asyncio.sleep(self.heartbeat_interval_in_seconds)
