"""The Mac's capacity, as shown by GET /status and sent to the backend in every heartbeat.
Matches HeartbeatRequest in backend/app/modules/nodes/schemas.py."""

from pydantic import BaseModel

from app.modules.inference_engine.schemas import InferenceEngineStatusResponse


class NodeStatusResponse(BaseModel):
    total_cpu_cores: int
    total_memory_in_gigabytes: int
    total_disk_in_gigabytes: int
    agent_version: str
    # This Mac's IP address on the network it reaches the backend through, so the backend
    # can follow it when it changes. Empty when it cannot be found out.
    address: str | None = None
    # "bridged": instances have their own address on the office network and are reached directly.
    # "private": instances are on Tart's network inside this Mac, reached through the trinity-jump account.
    instance_network: str = "private"
    # exo, which runs language models on this Mac. Only in heartbeats, not in GET /status.
    inference_engine: InferenceEngineStatusResponse | None = None
    # This Mac's address on its Thunderbolt Bridge, where the other Macs copy models from. None without cables.
    thunderbolt_address: str | None = None
