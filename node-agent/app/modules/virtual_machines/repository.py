"""Runs tart commands on this Mac. Only VirtualMachineService uses this repository.

Tart is this module's data source, the way Postgres is for the backend's modules.
Every command is run with its arguments as a list (never through a shell), so nothing
in a name or key can be interpreted as a command.
"""

import asyncio
import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.core.configuration import Settings
from app.core.errors import TartCommandError
from app.core.logging import get_logger

logger = get_logger(__name__)

MEGABYTES_PER_GIGABYTE = 1024
# Downloading a base image the first time can take a long while.
CLONE_TIMEOUT_IN_SECONDS = 60 * 60
COMMAND_TIMEOUT_IN_SECONDS = 120
# Tart shows download progress as a number with a percent sign, for example "47%" or "47.5%".
PERCENT_PATTERN = re.compile(rb"(\d{1,3})(?:\.\d+)?%")
OUTPUT_KEPT_FOR_ERRORS_IN_BYTES = 2000
# Runs inside a VM: prints its first IPv4 address on a real network (not 127.0.0.1).
FIND_ADDRESS_INSIDE_VIRTUAL_MACHINE = "ip -4 -o address show scope global | awk '{ print $4 }' | cut -d/ -f1 | head -n 1"


class VirtualMachineRepository:
    def __init__(self, settings: Settings) -> None:
        self.tart_command = settings.tart_command
        self.tart_run_arguments = settings.tart_run_arguments
        self.bridged_network_interface = settings.bridged_network_interface.strip()
        self.log_folder = settings.virtual_machine_log_folder

    def uses_bridged_network(self) -> bool:
        return self.bridged_network_interface != ""

    async def list_virtual_machines(self) -> dict[str, str]:
        """Name → "running" or "stopped", for every VM Tart has on this Mac."""
        output = await self._run_tart(["list", "--format", "json"])
        states: dict[str, str] = {}
        for virtual_machine in json.loads(output or "[]"):
            is_running = virtual_machine.get("Running") or str(virtual_machine.get("State", "")).lower() == "running"
            states[virtual_machine["Name"]] = "running" if is_running else "stopped"
        return states

    async def clone(self, image: str, name: str, report_download_percent: Callable[[int], None]) -> None:
        """Copies the base image into a new VM, downloading it first if this Mac does not have it yet.

        Tart's output is read while it runs, and every percentage in it is passed to report_download_percent.
        """
        command = [self.tart_command, "clone", image, name]
        logger.info("tart.running", command=" ".join(command[:3]))
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

        recent_output = b""

        async def read_output() -> None:
            nonlocal recent_output
            while chunk := await process.stdout.read(1024):
                recent_output = (recent_output + chunk)[-OUTPUT_KEPT_FOR_ERRORS_IN_BYTES:]
                percentages = PERCENT_PATTERN.findall(chunk)
                if percentages:
                    report_download_percent(min(100, int(percentages[-1])))
            await process.wait()

        try:
            await asyncio.wait_for(read_output(), timeout=CLONE_TIMEOUT_IN_SECONDS)
        except TimeoutError as error:
            process.kill()
            raise TartCommandError(f"tart clone took longer than {CLONE_TIMEOUT_IN_SECONDS} seconds.") from error

        if process.returncode != 0:
            message = recent_output.decode(errors="replace").strip()
            raise TartCommandError(f"tart clone failed: {message}")

    async def set_size(self, name: str, cpu_cores: int, memory_in_gigabytes: int, disk_in_gigabytes: int) -> None:
        # Tart takes memory in megabytes and disk in gigabytes. A disk can only grow, never shrink.
        await self._run_tart([
            "set", name,
            "--cpu", str(cpu_cores),
            "--memory", str(memory_in_gigabytes * MEGABYTES_PER_GIGABYTE),
            "--disk-size", str(disk_in_gigabytes),
        ])

    def start_in_background(self, name: str) -> None:
        """`tart run` keeps running for as long as the VM does, so it is started as its own process.

        start_new_session: the VM keeps running even if the node-agent is restarted.
        """
        self.log_folder.mkdir(parents=True, exist_ok=True)
        log_file = (self.log_folder / f"{name}.log").open("ab")
        network_arguments = (
            [f"--net-bridged={self.bridged_network_interface}"] if self.uses_bridged_network() else []
        )
        subprocess.Popen(
            [self.tart_command, "run", name, "--no-graphics", *network_arguments, *self.tart_run_arguments],
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        log_file.close()

    async def get_ip_address(self, name: str, wait_in_seconds: int) -> str | None:
        if self.uses_bridged_network():
            return await self._get_ip_address_from_inside(name, wait_in_seconds)
        try:
            output = await self._run_tart(
                ["ip", name, "--wait", str(wait_in_seconds)], timeout_in_seconds=wait_in_seconds + 10
            )
        except TartCommandError:
            return None
        return output.strip() or None

    async def _get_ip_address_from_inside(self, name: str, wait_in_seconds: int) -> str | None:
        """A bridged VM gets its address from the office network, which `tart ip` does not know about
        (it reads Tart's private network), so the VM itself is asked, through Tart's guest agent.
        Right after boot the guest agent or the address may not be there yet, so this keeps asking.
        """
        deadline = asyncio.get_running_loop().time() + wait_in_seconds
        while True:
            try:
                output = await self._run_tart(
                    ["exec", name, "sh", "-c", FIND_ADDRESS_INSIDE_VIRTUAL_MACHINE], timeout_in_seconds=10
                )
                if output.strip():
                    return output.strip()
            except TartCommandError:
                pass
            if asyncio.get_running_loop().time() >= deadline:
                return None
            await asyncio.sleep(2)

    async def run_inside(self, name: str, command: list[str], input_text: str) -> None:
        """Runs a command inside the VM through Tart's guest agent, sending input_text to it."""
        await self._run_tart(["exec", "-i", name, *command], input_text=input_text)

    async def stop(self, name: str) -> None:
        await self._run_tart(["stop", name])

    async def delete(self, name: str) -> None:
        await self._run_tart(["delete", name])

    def read_log_tail(self, name: str, number_of_characters: int = 500) -> str:
        log_path = Path(self.log_folder / f"{name}.log")
        if not log_path.exists():
            return ""
        return log_path.read_text(errors="replace")[-number_of_characters:]

    async def _run_tart(
        self,
        arguments: list[str],
        input_text: str | None = None,
        timeout_in_seconds: int = COMMAND_TIMEOUT_IN_SECONDS,
    ) -> str:
        command = [self.tart_command, *arguments]
        logger.info("tart.running", command=" ".join(command[:3]))
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE if input_text is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            output, error_output = await asyncio.wait_for(
                process.communicate(input_text.encode() if input_text is not None else None),
                timeout=timeout_in_seconds,
            )
        except TimeoutError as error:
            process.kill()
            raise TartCommandError(f"tart {arguments[0]} took longer than {timeout_in_seconds} seconds.") from error

        if process.returncode != 0:
            message = (error_output or output).decode(errors="replace").strip()
            raise TartCommandError(f"tart {arguments[0]} failed: {message}")
        return output.decode(errors="replace")
