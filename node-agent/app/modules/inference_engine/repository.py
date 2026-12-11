"""exo on this Mac: its files, starting and stopping it with launchctl, and its API on localhost.
Also asks the backend for exo's secrets. Only InferenceEngineService uses this repository.

exo is this module's data source, the way tart is for virtual_machines. Its API has no login, so it is
only ever reached here, on this Mac; setup-mac.sh's firewall rule keeps the office network away from it.
"""

import asyncio
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.configuration import Settings
from app.core.errors import InferenceEngineError

# The launchd label of exo; its file is written by setup-mac.sh next to exo, not in ~/Library/LaunchAgents,
# so macOS never starts exo by itself.
LAUNCH_LABEL = "com.trinity.exo"
VERSION_FOLDER_PATTERN = re.compile(r"^[0-9]+(\.[0-9]+)+$")
LAUNCHCTL_TIMEOUT_IN_SECONDS = 60
BACKEND_REQUEST_TIMEOUT_IN_SECONDS = 20

QUICK_REQUEST_TIMEOUT_IN_SECONDS = 5
# A long answer from a big model can stream for many minutes; only connecting must be quick.
FORWARDED_REQUEST_TIMEOUT = httpx.Timeout(connect=5, read=15 * 60, write=60, pool=5)
# Headers passed through each way. Others (such as the agent token, or hop-by-hop headers) are not.
FORWARDED_REQUEST_HEADERS = {"content-type", "accept", "x-request-id"}
FORWARDED_RESPONSE_HEADERS = {"content-type", "cache-control", "retry-after"}


@dataclass
class ForwardedResponse:
    """exo's answer: its status and headers now, its body as it arrives (chat answers stream)."""

    status_code: int
    headers: dict[str, str]
    body: AsyncIterator[bytes]


class InferenceEngineRepository:
    def __init__(self, settings: Settings) -> None:
        self.inference_engine_url = settings.inference_engine_url.rstrip("/")
        self.folder = settings.inference_engine_folder
        self.language_models_folder = settings.language_models_folder
        self.launchctl_command = settings.launchctl_command
        self.backend_url = settings.backend_url.rstrip("/")
        self.node_id = settings.node_id
        self.agent_token = settings.agent_token
        self.launch_file = self.folder / f"{LAUNCH_LABEL}.plist"
        self.settings_file = self.folder / "exo.env"
        # exo reads the token from HF_HOME/token at every download, so a new token needs no restart.
        self.hugging_face_folder = self.folder / "huggingface"
        self.service_target = f"gui/{os.getuid()}/{LAUNCH_LABEL}"

    # ── Files setup-mac.sh installed ────────────────────────────────────────

    def find_installed_version(self) -> str | None:
        """The exo version setup-mac.sh installed, or None when exo (or its launchd file) is not there."""
        if not self.launch_file.is_file() or not self.folder.is_dir():
            return None
        versions = [
            folder.name
            for folder in self.folder.iterdir()
            if VERSION_FOLDER_PATTERN.match(folder.name) and os.access(folder / "exo", os.X_OK)
        ]
        return max(versions, key=lambda version: [int(part) for part in version.split(".")], default=None)

    # ── Starting and stopping, with launchctl ──────────────────────────────

    async def is_loaded(self) -> bool:
        return (await self._run_launchctl("print", self.service_target))[0] == 0

    async def load(self) -> None:
        exit_status, output = await self._run_launchctl("bootstrap", f"gui/{os.getuid()}", str(self.launch_file))
        if exit_status != 0:
            raise InferenceEngineError(f"macOS would not start exo (launchctl bootstrap: {output.strip()})")

    async def unload(self) -> None:
        exit_status, output = await self._run_launchctl("bootout", self.service_target)
        if exit_status != 0 and await self.is_loaded():
            raise InferenceEngineError(f"macOS would not stop exo (launchctl bootout: {output.strip()})")

    async def restart(self) -> None:
        exit_status, output = await self._run_launchctl("kickstart", "-k", self.service_target)
        if exit_status != 0:
            raise InferenceEngineError(f"macOS would not restart exo (launchctl kickstart: {output.strip()})")

    async def _run_launchctl(self, *arguments: str) -> tuple[int, str]:
        process = await asyncio.create_subprocess_exec(
            self.launchctl_command,
            *arguments,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), LAUNCHCTL_TIMEOUT_IN_SECONDS)
        except TimeoutError:
            process.kill()
            return 1, f"launchctl {arguments[0]} took longer than {LAUNCHCTL_TIMEOUT_IN_SECONDS} seconds"
        return process.returncode or 0, output.decode(errors="replace")

    # ── exo's settings, from the backend ───────────────────────────────────

    async def fetch_settings_from_backend(self) -> dict:
        """The cluster key and the Hugging Face token. Raises httpx.HTTPError when the backend cannot be reached."""
        async with httpx.AsyncClient(timeout=BACKEND_REQUEST_TIMEOUT_IN_SECONDS) as client:
            response = await client.get(
                f"{self.backend_url}/api/language-models/inference-engine-settings",
                params={"node_id": self.node_id},
                headers={"Authorization": f"Bearer {self.agent_token}"},
            )
            response.raise_for_status()
            return response.json()

    def write_settings_file(self, cluster_key: str) -> bool:
        """exo.env, which exo's start script reads. Returns whether it changed (exo then needs a restart)."""
        contents = (
            "# exo's settings on this Mac, written by the node-agent. Secret: only this user can read it.\n"
            "# Only exo with the same key joins Trinity's cluster; it also encrypts the traffic between the Macs.\n"
            f"EXO_LIBP2P_NAMESPACE={cluster_key}\n"
            f"EXO_DEFAULT_MODELS_DIR={self.language_models_folder}\n"
            f"HF_HOME={self.hugging_face_folder}\n"
            "# exo never downloads: the node-agent puts each model here, at the revision Trinity checked.\n"
            "EXO_OFFLINE=true\n"
            "# exo's own files, including the model cards the node-agent writes for it.\n"
            f"EXO_HOME={self.folder / 'home'}\n"
        )
        self.language_models_folder.mkdir(parents=True, exist_ok=True)
        return self._write_private_file(self.settings_file, contents)

    def write_hugging_face_token(self, hugging_face_token: str) -> None:
        """exo reads it at every download. Empty: the file is removed, and only public models download."""
        token_file = self.hugging_face_folder / "token"
        if hugging_face_token:
            self._write_private_file(token_file, hugging_face_token)
        else:
            token_file.unlink(missing_ok=True)

    @staticmethod
    def _write_private_file(path: Path, contents: str) -> bool:
        """Writes the file readable only by this user, all at once. Returns whether its contents changed."""
        try:
            if path.read_text() == contents:
                return False
        except OSError:
            pass
        path.parent.mkdir(parents=True, exist_ok=True)
        new_path = path.with_name(path.name + ".new")
        file_descriptor = os.open(new_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(file_descriptor, "w") as file:
            file.write(contents)
        os.chmod(new_path, 0o600)
        os.replace(new_path, path)
        return True

    # ── exo's API ───────────────────────────────────────────────────────────

    async def get_exo_node_id(self) -> str | None:
        """exo's id for this Mac, or None when exo does not answer."""
        try:
            async with httpx.AsyncClient(timeout=QUICK_REQUEST_TIMEOUT_IN_SECONDS) as client:
                response = await client.get(f"{self.inference_engine_url}/node_id")
        except httpx.HTTPError:
            return None
        if not response.is_success:
            return None
        # exo answers with the id as a JSON string.
        return response.text.strip().strip('"') or None

    async def forward(
        self, method: str, path: str, query: str, headers: dict[str, str], body: bytes
    ) -> ForwardedResponse:
        """Sends one request to exo as it came, and gives back exo's answer while it streams."""
        url = f"{self.inference_engine_url}/{path.lstrip('/')}" + (f"?{query}" if query else "")
        request_headers = {name: value for name, value in headers.items() if name.lower() in FORWARDED_REQUEST_HEADERS}
        client = httpx.AsyncClient(timeout=FORWARDED_REQUEST_TIMEOUT)
        try:
            response = await client.send(
                client.build_request(method, url, headers=request_headers, content=body), stream=True
            )
        except httpx.HTTPError as error:
            await client.aclose()
            raise InferenceEngineError(f"exo on this Mac does not answer: {error}") from error

        async def stream_body() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_raw():
                    yield chunk
            finally:
                await response.aclose()
                await client.aclose()

        return ForwardedResponse(
            status_code=response.status_code,
            headers={
                name: value for name, value in response.headers.items() if name.lower() in FORWARDED_RESPONSE_HEADERS
            },
            body=stream_body(),
        )
