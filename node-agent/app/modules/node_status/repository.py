"""Reads this Mac's hardware from macOS, and sends heartbeats to the backend.
Only NodeStatusService uses this repository."""

import os
import shutil
import subprocess
from pathlib import Path

import httpx

from app.core.configuration import Settings

BYTES_PER_GIGABYTE = 1024**3
HEARTBEAT_TIMEOUT_IN_SECONDS = 10


class NodeStatusRepository:
    def __init__(self, settings: Settings) -> None:
        self.backend_url = settings.backend_url.rstrip("/")
        self.node_id = settings.node_id
        self.agent_token = settings.agent_token
        self.tart_storage_folder = settings.tart_storage_folder

    @staticmethod
    def read_cpu_cores() -> int:
        return os.cpu_count() or 0

    @staticmethod
    def read_memory_in_bytes() -> int:
        try:
            # macOS
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, check=True).stdout)
        except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
            # Linux, only used when testing the agent in a container
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
            return 0

    def read_disk_in_bytes(self) -> int:
        """Size of the disk that holds Tart's VMs."""
        folder = self.tart_storage_folder if self.tart_storage_folder.exists() else Path.home()
        return shutil.disk_usage(folder).total

    async def send_heartbeat(self, report: dict) -> None:
        async with httpx.AsyncClient(timeout=HEARTBEAT_TIMEOUT_IN_SECONDS) as client:
            response = await client.post(
                f"{self.backend_url}/api/nodes/{self.node_id}/heartbeat",
                json=report,
                headers={"Authorization": f"Bearer {self.agent_token}"},
            )
            response.raise_for_status()
