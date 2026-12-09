"""The Mac's capacity, as shown by GET /status and sent to the backend in every heartbeat.
Matches HeartbeatRequest in backend/app/modules/nodes/schemas.py."""

from pydantic import BaseModel


class NodeStatusResponse(BaseModel):
    total_cpu_cores: int
    total_memory_in_gigabytes: int
    total_disk_in_gigabytes: int
    agent_version: str
