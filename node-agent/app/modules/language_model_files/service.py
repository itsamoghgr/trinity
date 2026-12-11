"""Keeps this Mac's language model files in step with the library.

Every 5 seconds the node-agent asks the backend for this Mac's plan: the models it should have, and where
to get each one (Hugging Face, or another Mac over Thunderbolt). It downloads or copies one model at a time,
exactly the revision the library checked, checks every file, then gives exo a model card for it so exo
never asks Hugging Face itself (exo runs with EXO_OFFLINE). It reports how each model is going, and deletes
the models it put here that left the library.

Other Macs copy finished models from here, with a ticket the backend signed with this Mac's agent token.
"""

import asyncio
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from app.core.errors import AuthenticationError, NotFoundError
from app.core.logging import get_logger
from app.modules.language_model_files.repository import (
    REVISION_HEADER,
    TICKET_EXPIRES_HEADER,
    TICKET_HEADER,
    FileCheckError,
    LanguageModelFilesRepository,
)
from app.modules.language_model_files.schemas import (
    CopyInstruction,
    CopyReport,
    CopySource,
    CopyState,
    ModelFiles,
)

logger = get_logger(__name__)

BYTES_IN_A_GIGABYTE = 1024**3
# Left free on the disk, for macOS, the VMs and exo.
DISK_KEPT_FREE_IN_BYTES = 20 * BYTES_IN_A_GIGABYTE
# A failed download is tried again after this long (sooner when the plan names another source).
RETRY_AFTER_IN_SECONDS = 10 * 60
# While a model is downloading or copying, how often its progress goes to the backend.
SECONDS_BETWEEN_PROGRESS_REPORTS = 2
# Not needed to run a model with MLX: PyTorch originals and other formats some repositories also carry.
SKIPPED_FOLDERS = ("original/", "metal/")
# config.json names for the number of layers, in the order exo 1.0.71 reads them.
LAYER_COUNT_NAMES = ("num_hidden_layers", "num_layers", "n_layer", "n_layers", "num_decoder_layers", "decoder_layers")
# Architectures exo 1.0.71 can split layer by layer across Macs (Tensor); others are split in stages.
TENSOR_ARCHITECTURES = {
    "Glm4MoeLiteForCausalLM",
    "GlmMoeDsaForCausalLM",
    "DeepseekV32ForCausalLM",
    "DeepseekV3ForCausalLM",
    "Qwen3NextForCausalLM",
    "Qwen3MoeForCausalLM",
    "Qwen3_5MoeForConditionalGeneration",
    "Qwen3_5ForConditionalGeneration",
    "Qwen3VLForConditionalGeneration",
    "MiniMaxM2ForCausalLM",
    "LlamaForCausalLM",
    "GptOssForCausalLM",
    "Step3p5ForCausalLM",
    "NemotronHForCausalLM",
    "Gemma4ForConditionalGeneration",
}


@dataclass
class Work:
    """The model being downloaded or copied now."""

    instruction: CopyInstruction
    bytes_done: int = 0
    bytes_total: int | None = None
    task: asyncio.Task | None = field(default=None, repr=False)


@dataclass
class Failure:
    source: CopySource
    problem: str
    failed_at: float


def folder_name_of(repository: str) -> str:
    """Where exo looks for a model: "mlx-community/Qwen3-4B-4bit" → "mlx-community--Qwen3-4B-4bit"."""
    return repository.replace("/", "--")


def copy_ticket_message(folder_name: str, revision: str, expires_at: int) -> str:
    """What a copy ticket signs; the backend builds the same text (language_models service)."""
    return f"copy:{folder_name}:{revision}:{expires_at}"


class LanguageModelFilesService:
    def __init__(self, repository: LanguageModelFilesRepository, agent_token: str, interval_in_seconds: int) -> None:
        self.repository = repository
        self.agent_token = agent_token
        self.interval_in_seconds = interval_in_seconds
        self.work: Work | None = None
        self.failures: dict[str, Failure] = {}

    async def keep_files_in_step_forever(self) -> None:
        """Runs for as long as the node-agent does. Nothing that goes wrong here stops it."""
        was_failing = False
        while True:
            try:
                await self.follow_plan_once()
                was_failing = False
            except httpx.HTTPError as error:
                if not was_failing:
                    logger.warning("language_model_files.backend_unreachable", error=str(error))
                was_failing = True
            except Exception:
                logger.exception("language_model_files.check_failed")
            # While a model is coming, its progress is reported every 2 seconds, so the portal follows it live.
            await asyncio.sleep(SECONDS_BETWEEN_PROGRESS_REPORTS if self.work is not None else self.interval_in_seconds)

    async def follow_plan_once(self) -> None:
        plan = await self.repository.fetch_plan()
        wanted = {instruction.hugging_face_repository for instruction in plan.copies}
        if self.work is not None and self.work.instruction.hugging_face_repository not in wanted:
            # Language models were switched off here, or the model left the library: stop, keep what came.
            self.work.task.cancel()
            self.work = None
        self._delete_models_not_in(plan.keep)
        reports = [self._follow(instruction) for instruction in plan.copies]
        if reports:
            await self.repository.send_reports(reports)

    def _follow(self, instruction: CopyInstruction) -> CopyReport:
        repository = instruction.hugging_face_repository
        folder_name = folder_name_of(repository)
        report = CopyReport(hugging_face_repository=repository, state=CopyState.WAITING)

        finished = self.repository.read_finished_files(folder_name)
        if finished is not None and finished.revision == instruction.revision:
            total = sum(model_file.size for model_file in finished.files)
            try:
                if not self.repository.has_model_card(folder_name):
                    self._write_model_card(repository, folder_name, total)
            except (OSError, ValueError) as error:
                return report.model_copy(update={"state": CopyState.FAILED, "problem": str(error)})
            return report.model_copy(update={"state": CopyState.READY, "bytes_done": total, "bytes_total": total})

        if self.work is not None and self.work.instruction.hugging_face_repository == repository:
            return self._report_work(report)

        failure = self.failures.get(repository)
        if failure is not None and (
            failure.source == instruction.source or instruction.source == CopySource.WAIT
        ) and time.monotonic() - failure.failed_at < RETRY_AFTER_IN_SECONDS:
            return report.model_copy(update={"state": CopyState.FAILED, "problem": failure.problem})

        if instruction.source == CopySource.WAIT or self.work is not None:
            return report  # waiting: for another Mac, or for this one to finish the model it is on
        self._start(instruction)
        return self._report_work(report)

    def _report_work(self, report: CopyReport) -> CopyReport:
        work = self.work
        state = CopyState.COPYING if work.instruction.source == CopySource.MAC else CopyState.DOWNLOADING
        return report.model_copy(
            update={"state": state, "bytes_done": work.bytes_done, "bytes_total": work.bytes_total}
        )

    def _start(self, instruction: CopyInstruction) -> None:
        self.failures.pop(instruction.hugging_face_repository, None)
        self.work = Work(instruction=instruction)
        self.work.task = asyncio.create_task(self._fetch(self.work))

    async def _fetch(self, work: Work) -> None:
        instruction = work.instruction
        repository = instruction.hugging_face_repository
        folder_name = folder_name_of(repository)
        logger.info("language_model_files.started", model=repository, source=instruction.source.value)
        try:
            if instruction.source == CopySource.MAC:
                headers = {
                    TICKET_HEADER: instruction.copy_ticket or "",
                    TICKET_EXPIRES_HEADER: str(instruction.copy_ticket_expires_at or 0),
                    REVISION_HEADER: instruction.revision,
                }
                source_files = await self.repository.fetch_files_from_mac(instruction.copy_url or "", headers)
                if source_files.revision != instruction.revision:
                    raise FileCheckError("The other Mac has a different revision of this model.")
                files = source_files.files
            else:
                files = await self.repository.list_hugging_face_files(repository, instruction.revision)
            files = [
                model_file for model_file in files if not model_file.path.startswith(SKIPPED_FOLDERS)
            ]
            unfinished = self.repository.unfinished_folder(folder_name)
            work.bytes_total = sum(model_file.size for model_file in files)
            work.bytes_done = self.repository.bytes_already_in(unfinished, files)
            self._check_disk_space(work.bytes_total - work.bytes_done)

            def on_progress(byte_count: int) -> None:
                work.bytes_done += byte_count

            for model_file in files:
                target = unfinished / model_file.path
                if instruction.source == CopySource.MAC:
                    await self.repository.download_from_mac(
                        instruction.copy_url or "", headers, model_file, target, on_progress
                    )
                else:
                    await self.repository.download_from_hugging_face(
                        repository, instruction.revision, model_file, target, on_progress
                    )
                # Counted again from the disk, in case a file had to start over.
                work.bytes_done = self.repository.bytes_already_in(unfinished, files)

            await asyncio.to_thread(self.repository.write_weights_index_if_missing, unfinished)
            self.repository.finish(
                folder_name, ModelFiles(hugging_face_repository=repository, revision=instruction.revision, files=files)
            )
            self._write_model_card(repository, folder_name, work.bytes_total)
            logger.info("language_model_files.finished", model=repository)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            problem = self._describe(error, instruction.source)
            logger.warning("language_model_files.failed", model=repository, problem=problem)
            self.failures[repository] = Failure(instruction.source, problem, time.monotonic())
        finally:
            if self.work is work:
                self.work = None

    def _check_disk_space(self, bytes_still_needed: int) -> None:
        free = self.repository.free_disk_in_bytes()
        if bytes_still_needed + DISK_KEPT_FREE_IN_BYTES > free:
            needed = (bytes_still_needed + DISK_KEPT_FREE_IN_BYTES) / BYTES_IN_A_GIGABYTE
            raise FileCheckError(
                f"Not enough disk space: it needs {needed:.0f} GB (with 20 GB kept free), "
                f"and {free / BYTES_IN_A_GIGABYTE:.0f} GB is free."
            )

    @staticmethod
    def _describe(error: Exception, source: CopySource) -> str:
        where = "the other Mac" if source == CopySource.MAC else "Hugging Face"
        if isinstance(error, httpx.HTTPStatusError):
            status_code = error.response.status_code
            if source == CopySource.HUGGING_FACE and status_code in (401, 403):
                return (
                    "Hugging Face refused the download: the model is gated. Accept its terms on huggingface.co "
                    "and set a Hugging Face token in Settings › System."
                )
            return f"{where} answered {status_code}."
        if isinstance(error, httpx.HTTPError):
            return f"Could not reach {where}: {error.__class__.__name__} {error}".strip()
        if isinstance(error, FileCheckError):
            return str(error)
        if isinstance(error, OSError):
            return f"Could not write the files: {error}"
        return f"Something went wrong: {error}"

    def _delete_models_not_in(self, keep: list[CopyInstruction]) -> None:
        wanted = {folder_name_of(instruction.hugging_face_repository): instruction.revision for instruction in keep}
        busy = folder_name_of(self.work.instruction.hugging_face_repository) if self.work else None
        for folder_name in self.repository.list_trinity_folder_names():
            if folder_name == busy:
                continue
            finished = self.repository.read_finished_files(folder_name)
            left_the_library = folder_name not in wanted
            other_revision = finished is not None and finished.revision != wanted.get(folder_name)
            if left_the_library or other_revision:
                logger.info("language_model_files.deleted", folder=folder_name)
                self.repository.delete(folder_name)
        for repository in list(self.failures):
            if folder_name_of(repository) not in wanted:
                del self.failures[repository]

    # ── exo's model card ────────────────────────────────────────────────────

    def _write_model_card(self, repository: str, folder_name: str, size_in_bytes: int) -> None:
        """Tells exo the model's size and shape from its own config.json, the way exo would have asked
        Hugging Face for it. Raises ValueError when exo cannot run the model."""
        configuration = self.repository.read_model_configuration(folder_name)
        text_configuration = configuration.get("text_config") or {}

        def read(*names: str):
            # A multimodal model describes its language part in text_config, which exo prefers.
            for source in (text_configuration, configuration):
                for name in names:
                    if source.get(name) is not None:
                        return source[name]
            return None

        layer_count = read(*LAYER_COUNT_NAMES)
        hidden_size = read("hidden_size")
        if not isinstance(layer_count, int) or layer_count <= 0 or not isinstance(hidden_size, int) or hidden_size <= 0:
            raise ValueError("exo cannot run this model: its config.json does not give its layers and hidden size.")
        architectures = read("architectures") or []
        key_value_heads = read("num_key_value_heads")
        context_length = read("max_position_embeddings")
        lines = [
            "# Written by Trinity's node-agent from the model's config.json, so exo never asks Hugging Face.",
            f"model_id = {json.dumps(repository)}",
            f"n_layers = {layer_count}",
            f"hidden_size = {hidden_size}",
            f"supports_tensor = {'true' if architectures in [[name] for name in TENSOR_ARCHITECTURES] else 'false'}",
            'tasks = ["TextGeneration"]',
            f"context_length = {context_length if isinstance(context_length, int) else 0}",
            "trust_remote_code = false",
        ]
        if isinstance(key_value_heads, int) and key_value_heads > 0:
            lines.append(f"num_key_value_heads = {key_value_heads}")
        lines += ["", "[storage_size]", f"in_bytes = {size_in_bytes}", ""]
        self.repository.write_model_card(folder_name, "\n".join(lines))

    # ── Serving finished models to other Macs ──────────────────────────────

    def get_files_for_another_mac(self, folder_name: str, ticket: str, expires_at: str, revision: str) -> ModelFiles:
        self._check_ticket(folder_name, ticket, expires_at, revision)
        finished = self.repository.read_finished_files(folder_name)
        if finished is None or finished.revision != revision:
            raise NotFoundError("This Mac does not have that model (or not that revision).")
        return finished

    def get_file_for_another_mac(
        self, folder_name: str, file_path: str, ticket: str, expires_at: str, revision: str
    ) -> Path:
        finished = self.get_files_for_another_mac(folder_name, ticket, expires_at, revision)
        # Only files the model's record lists are served, so no other file on this Mac can be asked for.
        model_file = next((model_file for model_file in finished.files if model_file.path == file_path), None)
        if model_file is None:
            raise NotFoundError("That file is not part of this model.")
        return self.repository.finished_file_path(folder_name, model_file)

    def _check_ticket(self, folder_name: str, ticket: str, expires_at: str, revision: str) -> None:
        try:
            expires_at_number = int(expires_at)
        except ValueError:
            raise AuthenticationError("Missing or wrong copy ticket.") from None
        expected = hmac.new(
            self.agent_token.encode(),
            copy_ticket_message(folder_name, revision, expires_at_number).encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(ticket, expected):
            raise AuthenticationError("Missing or wrong copy ticket.")
        if expires_at_number < time.time():
            raise AuthenticationError("The copy ticket has expired.")
