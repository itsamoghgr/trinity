"""Reads this Mac's hardware from macOS, and sends heartbeats to the backend.
Only NodeStatusService uses this repository."""

import os
import shutil
import socket
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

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
        self.bridged_network_interface = settings.bridged_network_interface.strip()

    def read_instance_network(self) -> str:
        return "bridged" if self.bridged_network_interface else "private"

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

    @staticmethod
    def find_thunderbolt_address() -> str | None:
        """The IPv4 address of the Thunderbolt Bridge (bridge0), which macOS sets up when Thunderbolt cables
        join the Macs. None without cables, or when not on macOS."""
        try:
            result = subprocess.run(
                ["ipconfig", "getifaddr", "bridge0"], capture_output=True, text=True, timeout=5, check=False
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        address = result.stdout.strip()
        return address if result.returncode == 0 and address else None

    def find_own_address(self) -> str | None:
        """The IP address this Mac uses to reach the backend: the one the backend can reach it on.

        Connecting a UDP socket sends nothing; it only makes macOS choose the network and the address
        it would use, which works the same on Ethernet, Wi-Fi and Tart's private network.
        """
        backend_url = urlsplit(self.backend_url)
        if not backend_url.hostname:
            return None
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_socket:
                udp_socket.connect((backend_url.hostname, backend_url.port or 80))
                return udp_socket.getsockname()[0]
        except OSError:
            return None

    async def send_heartbeat(self, report: dict) -> dict:
        """Returns the backend's answer: this Mac as the backend sees it (NodeResponse)."""
        async with httpx.AsyncClient(timeout=HEARTBEAT_TIMEOUT_IN_SECONDS) as client:
            response = await client.post(
                f"{self.backend_url}/api/nodes/{self.node_id}/heartbeat",
                json=report,
                headers={"Authorization": f"Bearer {self.agent_token}"},
            )
            response.raise_for_status()
            return response.json()
