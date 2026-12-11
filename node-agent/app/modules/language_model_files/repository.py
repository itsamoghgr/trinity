"""The models' files: on this Mac's disk, on Hugging Face, and on the other Macs. Also asks the backend for
this Mac's plan and reports to it. Only LanguageModelFilesService uses this repository.

On disk, under language_models_folder:
    <organisation>--<name>/                 a finished model, where exo looks for it (EXO_DEFAULT_MODELS_DIR)
        .trinity-revision                   the Hugging Face commit it is, written last
        .trinity-files.json                 its files and their checksums, for checking and for other Macs
    .unfinished/<organisation>--<name>/     a download or copy under way; resumed after a restart
exo's model card for each finished model goes in exo's home folder (custom_model_cards), so exo never asks
Hugging Face about it.
"""

import hashlib
import json
import os
import shutil
import struct
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

import httpx

from app.core.configuration import Settings
from app.modules.language_model_files.schemas import CopyPlan, CopyReport, ModelFile, ModelFiles

BACKEND_REQUEST_TIMEOUT_IN_SECONDS = 20
# Connecting must be quick; a big file takes as long as it takes, but must keep arriving.
DOWNLOAD_TIMEOUT = httpx.Timeout(connect=15, read=120, write=60, pool=15)
CHUNK_SIZE_IN_BYTES = 8 * 1024 * 1024
REVISION_FILE = ".trinity-revision"
FILES_FILE = ".trinity-files.json"
UNFINISHED_FOLDER = ".unfinished"
# Headers that carry a copy ticket from one Mac to another.
TICKET_HEADER = "X-Trinity-Copy-Ticket"
TICKET_EXPIRES_HEADER = "X-Trinity-Copy-Expires"
REVISION_HEADER = "X-Trinity-Copy-Revision"

ProgressCallback = Callable[[int], None]


class FileCheckError(Exception):
    """A file arrived, but is not what it should be."""


class LanguageModelFilesRepository:
    def __init__(self, settings: Settings) -> None:
        self.backend_url = settings.backend_url.rstrip("/")
        self.node_id = settings.node_id
        self.agent_token = settings.agent_token
        self.hugging_face_url = settings.hugging_face_url.rstrip("/")
        self.models_folder = settings.language_models_folder
        self.hugging_face_token_file = settings.inference_engine_folder / "huggingface" / "token"
        self.model_cards_folder = settings.inference_engine_folder / "home" / "custom_model_cards"

    # ── The backend ─────────────────────────────────────────────────────────

    async def fetch_plan(self) -> CopyPlan:
        async with httpx.AsyncClient(timeout=BACKEND_REQUEST_TIMEOUT_IN_SECONDS) as client:
            response = await client.get(
                f"{self.backend_url}/api/language-models/copies/plan",
                params={"node_id": self.node_id},
                headers={"Authorization": f"Bearer {self.agent_token}"},
            )
            response.raise_for_status()
            return CopyPlan.model_validate(response.json())

    async def send_reports(self, reports: list[CopyReport]) -> None:
        async with httpx.AsyncClient(timeout=BACKEND_REQUEST_TIMEOUT_IN_SECONDS) as client:
            response = await client.put(
                f"{self.backend_url}/api/language-models/copies/report",
                params={"node_id": self.node_id},
                json={"copies": [report.model_dump(mode="json") for report in reports]},
                headers={"Authorization": f"Bearer {self.agent_token}"},
            )
            response.raise_for_status()

    # ── Hugging Face ────────────────────────────────────────────────────────

    async def list_hugging_face_files(self, repository: str, revision: str) -> list[ModelFile]:
        """Every file of the model at that revision, with its size and checksum. Raises httpx.HTTPError."""
        files: list[ModelFile] = []
        url: str | None = f"{self.hugging_face_url}/api/models/{repository}/tree/{revision}?recursive=true"
        async with httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT, headers=self._hugging_face_headers()) as client:
            while url:
                response = await client.get(url)
                response.raise_for_status()
                for entry in response.json():
                    if entry.get("type") != "file":
                        continue
                    large_file = entry.get("lfs") or {}
                    files.append(
                        ModelFile(
                            path=entry["path"],
                            size=int(large_file.get("size", entry.get("size", 0))),
                            sha256=large_file.get("oid"),
                            git_sha1=None if large_file else entry.get("oid"),
                        )
                    )
                # The list comes in pages; the next page's address is in the Link header.
                url = response.links.get("next", {}).get("url")
        return files

    async def download_from_hugging_face(
        self, repository: str, revision: str, model_file: ModelFile, target: Path, on_progress: ProgressCallback
    ) -> None:
        url = f"{self.hugging_face_url}/{repository}/resolve/{revision}/{quote(model_file.path)}"
        await self._download(url, self._hugging_face_headers(), model_file, target, on_progress)

    def _hugging_face_headers(self) -> dict[str, str]:
        """With Trinity's Hugging Face token (for gated models) when one is set in Settings › System.
        httpx does not pass it on when Hugging Face redirects to its file storage elsewhere."""
        try:
            token = self.hugging_face_token_file.read_text().strip()
        except OSError:
            token = ""
        return {"Authorization": f"Bearer {token}"} if token else {}

    # ── Other Macs, over Thunderbolt ───────────────────────────────────────

    async def fetch_files_from_mac(self, copy_url: str, headers: dict[str, str]) -> ModelFiles:
        async with httpx.AsyncClient(timeout=BACKEND_REQUEST_TIMEOUT_IN_SECONDS) as client:
            response = await client.get(f"{copy_url}/files", headers=headers)
            response.raise_for_status()
            return ModelFiles.model_validate(response.json())

    async def download_from_mac(
        self,
        copy_url: str,
        headers: dict[str, str],
        model_file: ModelFile,
        target: Path,
        on_progress: ProgressCallback,
    ) -> None:
        await self._download(f"{copy_url}/files/{quote(model_file.path)}", headers, model_file, target, on_progress)

    async def _download(
        self, url: str, headers: dict[str, str], model_file: ModelFile, target: Path, on_progress: ProgressCallback
    ) -> None:
        """Downloads one file to target, resuming what is already there, and checks it.
        Raises httpx.HTTPError or FileCheckError."""
        target.parent.mkdir(parents=True, exist_ok=True)
        size_so_far = target.stat().st_size if target.exists() else 0
        if size_so_far > model_file.size:
            target.unlink()
            size_so_far = 0
        if size_so_far < model_file.size:
            request_headers = dict(headers)
            if size_so_far:
                request_headers["Range"] = f"bytes={size_so_far}-"
            async with (
                httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT, follow_redirects=True) as client,
                client.stream("GET", url, headers=request_headers) as response,
            ):
                response.raise_for_status()
                if size_so_far and response.status_code != httpx.codes.PARTIAL_CONTENT:
                    size_so_far = 0  # the server sent the whole file instead
                with target.open("ab" if size_so_far else "wb") as file:
                    async for chunk in response.aiter_bytes(CHUNK_SIZE_IN_BYTES):
                        file.write(chunk)
                        on_progress(len(chunk))
        self.check_file(target, model_file)

    @staticmethod
    def check_file(path: Path, model_file: ModelFile) -> None:
        """Raises FileCheckError when the file's size or checksum is not the expected one (and deletes it)."""
        size = path.stat().st_size
        problem = None
        if size != model_file.size:
            problem = f"{model_file.path} is {size} bytes instead of {model_file.size}"
        elif model_file.sha256 or model_file.git_sha1:
            checksum = hashlib.sha256() if model_file.sha256 else hashlib.sha1()
            if not model_file.sha256:
                # git's checksum of a file covers a short header, then the contents.
                checksum.update(f"blob {size}\0".encode())
            with path.open("rb") as file:
                while chunk := file.read(CHUNK_SIZE_IN_BYTES):
                    checksum.update(chunk)
            if checksum.hexdigest() != (model_file.sha256 or model_file.git_sha1):
                problem = f"{model_file.path} does not match its checksum"
        if problem:
            path.unlink(missing_ok=True)
            raise FileCheckError(problem)

    # ── This Mac's disk ─────────────────────────────────────────────────────

    def finished_folder(self, folder_name: str) -> Path:
        return self.models_folder / folder_name

    def unfinished_folder(self, folder_name: str) -> Path:
        return self.models_folder / UNFINISHED_FOLDER / folder_name

    def read_finished_files(self, folder_name: str) -> ModelFiles | None:
        """The record of a finished model folder, or None when it is not finished (or not Trinity's)."""
        folder = self.finished_folder(folder_name)
        try:
            revision = (folder / REVISION_FILE).read_text().strip()
            model_files = ModelFiles.model_validate_json((folder / FILES_FILE).read_text())
        except (OSError, ValueError):
            return None
        return model_files if model_files.revision == revision else None

    def finish(self, folder_name: str, model_files: ModelFiles) -> None:
        """Moves an unfinished folder into place once every file is there and checked. The revision file is
        written last: until it is there, the folder does not count as finished."""
        unfinished = self.unfinished_folder(folder_name)
        (unfinished / FILES_FILE).write_text(model_files.model_dump_json(indent=2))
        finished = self.finished_folder(folder_name)
        if finished.exists():
            shutil.rmtree(finished)
        os.replace(unfinished, finished)
        (finished / REVISION_FILE).write_text(model_files.revision + "\n")

    def list_trinity_folder_names(self) -> list[str]:
        """Model folders this node-agent made (finished or not). Anything else in the folder is left alone."""
        names = []
        for parent in (self.models_folder, self.models_folder / UNFINISHED_FOLDER):
            if parent.is_dir():
                names += [
                    folder.name
                    for folder in parent.iterdir()
                    if folder.is_dir()
                    and not folder.name.startswith(".")
                    and (parent != self.models_folder or (folder / REVISION_FILE).exists())
                ]
        return sorted(set(names))

    def delete(self, folder_name: str) -> None:
        for folder in (self.finished_folder(folder_name), self.unfinished_folder(folder_name)):
            if folder.exists():
                shutil.rmtree(folder)
        (self.model_cards_folder / f"{folder_name}.toml").unlink(missing_ok=True)

    def free_disk_in_bytes(self) -> int:
        self.models_folder.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.models_folder).free

    def bytes_already_in(self, folder: Path, model_files: list[ModelFile]) -> int:
        total = 0
        for model_file in model_files:
            path = folder / model_file.path
            if path.is_file():
                total += min(path.stat().st_size, model_file.size)
        return total

    def write_weights_index_if_missing(self, folder: Path) -> None:
        """exo counts a model folder as complete only with a *.safetensors.index.json in it. Models with a
        single weights file sometimes have none: one is written from that file's own header."""
        if any(folder.glob("**/*.safetensors.index.json")):
            return
        weight_map: dict[str, str] = {}
        for weights_file in sorted(folder.glob("*.safetensors")):
            with weights_file.open("rb") as file:
                (header_length,) = struct.unpack("<Q", file.read(8))
                header = json.loads(file.read(header_length))
            weight_map.update({name: weights_file.name for name in header if name != "__metadata__"})
        index = {"metadata": {}, "weight_map": weight_map}
        (folder / "model.safetensors.index.json").write_text(json.dumps(index, indent=2))

    # ── exo's model cards ───────────────────────────────────────────────────

    def has_model_card(self, folder_name: str) -> bool:
        return (self.model_cards_folder / f"{folder_name}.toml").is_file()

    def read_model_configuration(self, folder_name: str) -> dict:
        """The model's config.json. Raises OSError or ValueError."""
        return json.loads((self.finished_folder(folder_name) / "config.json").read_text())

    def write_model_card(self, folder_name: str, contents: str) -> None:
        self.model_cards_folder.mkdir(parents=True, exist_ok=True)
        card_file = self.model_cards_folder / f"{folder_name}.toml"
        new_file = card_file.with_name(card_file.name + ".new")
        new_file.write_text(contents)
        os.replace(new_file, card_file)

    # ── Serving a model to other Macs ──────────────────────────────────────

    def finished_file_path(self, folder_name: str, model_file: ModelFile) -> Path:
        return self.finished_folder(folder_name) / model_file.path
