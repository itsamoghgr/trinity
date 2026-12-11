"""Business rules for the language model library: checking a Hugging Face model before it is added.

A model is added only when it is safe and Trinity can run it with exo:
    - it exists, is not disabled, and is not gated without access through Trinity's Hugging Face token
    - it is in MLX format (exo runs models with MLX; GGUF and standard formats are refused for now)
    - its weights are .safetensors files, and it has no pickle files, which can run code when loaded
    - it brings no code of its own (auto_map in config.json, or .py files)
    - it is a text or chat model
    - it is not in the library already
    - all the Macs together have enough memory for it
It is pinned to the revision it was checked at, so every Mac downloads exactly that.

Copies: every Mac with language models switched on gets every model in the library on its disk (exo runs a
model only from files on the Mac itself). One Mac downloads it from Hugging Face; the others copy it from a
Mac that has it, over the Thunderbolt cables, which is much faster and loads the office internet once. A Mac
the cables do not reach, or whose copy failed, downloads from Hugging Face itself. Each node-agent asks for
its plan after every heartbeat and reports how its copies are going.

Other modules call this service. They never use this module's repository or models directly.
This module depends on the audit logs, nodes, system settings and users services.
"""

import asyncio
import math
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from app.core.errors import ExternalServiceError, InvalidRequestError, NotFoundError, PermissionDeniedError
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.language_models.models import LanguageModel, LanguageModelCopy
from app.modules.language_models.repository import LanguageModelRepository
from app.modules.language_models.schemas import (
    CopyInstruction,
    CopyPlanResponse,
    CopyReportRequest,
    CopySource,
    CopyState,
    HuggingFaceSearchResult,
    InferenceEngineSettingsResponse,
    MacFit,
    LanguageModelCopyResponse,
    LanguageModelSummary,
    LanguageModelAddRequest,
    LanguageModelCheckRequest,
    LanguageModelCheckResponse,
    LanguageModelResponse,
)
from app.modules.nodes.schemas import NodeResponse, NodeStatus
from app.modules.nodes.service import NodeService
from app.modules.roles.schemas import PermissionKey
from app.modules.system_settings.service import SystemSettingsService
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService

BYTES_IN_A_GIGABYTE = 1024**3
# On top of the weights: 10% for MLX's own working memory, and 2 GB for conversations (the KV cache).
# Only an estimate for the library; exo works out the exact figure when it loads a model.
MEMORY_OVERHEAD_FRACTION = 0.10
MEMORY_FOR_CONVERSATIONS_IN_GIGABYTES = 2

# "organisation/model", as Hugging Face allows them.
REPOSITORY_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
HUGGING_FACE_ADDRESS_PREFIX = re.compile(r"^(https?://)?(www\.)?huggingface\.co/", re.IGNORECASE)
# What may follow the name in a pasted address, such as "/tree/main" or "/blob/main/README.md".
PAGE_SUFFIX_PATTERN = re.compile(r"/(tree|blob|resolve|discussions|commits)/.*$")

# Pipeline tags of models that answer in text. A model without a pipeline tag is let through.
# Asked of Hugging Face, so enough are left after models that do not answer in text are left out.
SEARCH_RESULTS_ASKED_FOR = 40
SEARCH_RESULTS_SHOWN = 20
# Each result's file sizes are asked of Hugging Face at the same time, at most this many at once.
SIZE_REQUESTS_AT_ONCE = 8
# Results that fit come first, then those that need several Macs; within each, most downloaded first.
FIT_ORDER = [MacFit.ONE_MAC, MacFit.SEVERAL_MACS, MacFit.UNKNOWN, MacFit.TOO_BIG]
QUANTIZATION_TAG_PATTERN = re.compile(r"^(\d{1,2})-?bit$")
CHAT_TEMPLATE_FILE = "chat_template.jinja"
TOOL_TEMPLATE_PATTERN = re.compile(r"\btools?\b|tool_calls")
TEXT_PIPELINE_TAGS = {"text-generation", "image-text-to-text"}
WEIGHTS_FILE_SUFFIX = ".safetensors"
# Weights saved with Python's pickle can run any code when they are loaded.
PICKLE_FILE_SUFFIXES = (".bin", ".pt", ".pth", ".ckpt", ".pkl", ".pickle")


# A ticket to copy a model from another Mac is good for this long; the plan hands out a new one every 30 seconds.
COPY_TICKET_LIFETIME_IN_SECONDS = 6 * 60 * 60
# A download that has not reported for this long counts as stopped (its Mac went away), so another Mac
# no longer waits for it.
DOWNLOAD_SILENCE_LIMIT = timedelta(minutes=5)
LONGEST_PROBLEM_TEXT = 1000


class LanguageModelService:
    def __init__(
        self,
        language_model_repository: LanguageModelRepository,
        node_service: NodeService,
        user_service: UserService,
        system_settings_service: SystemSettingsService,
        audit_log_service: AuditLogService,
    ) -> None:
        self.language_model_repository = language_model_repository
        self.node_service = node_service
        self.user_service = user_service
        self.system_settings_service = system_settings_service
        self.audit_log_service = audit_log_service

    async def list_models(self, acting_user: AuthenticatedUser) -> list[LanguageModelResponse]:
        language_models = await self.language_model_repository.list_models()
        adder_names: dict[uuid.UUID, str] = {}
        for language_model in language_models:
            adder_id = language_model.added_by_user_id
            if adder_id is not None and adder_id not in adder_names:
                adder_names[adder_id] = (await self.user_service.get_user(adder_id)).full_name
        copies_by_model = await self._copy_responses_by_model()
        return [
            self._to_response(language_model, adder_names.get(language_model.added_by_user_id), acting_user).model_copy(
                update={"copies": copies_by_model.get(language_model.id, [])}
            )
            for language_model in language_models
        ]

    async def search_models(self, search_text: str) -> list[HuggingFaceSearchResult]:
        """MLX chat and text models on Hugging Face whose name matches, each with its real size and whether it fits
        on the Macs: those that fit first, then most downloaded first. Each is marked when it is in the library
        already. Nothing else is checked here: choosing one runs the full check."""
        hugging_face_token = await self.system_settings_service.get_hugging_face_token()
        found_models = await self.language_model_repository.search_hugging_face_models(
            search_text, SEARCH_RESULTS_ASKED_FOR, hugging_face_token
        )
        repositories_in_library = {
            language_model.hugging_face_repository.lower()
            for language_model in await self.language_model_repository.list_models()
        }
        found_text_models: list[dict[str, Any]] = []
        for found_model in found_models:
            repository_name = found_model.get("id")
            pipeline_tag = found_model.get("pipeline_tag")
            if not isinstance(repository_name, str) or (
                pipeline_tag is not None and pipeline_tag not in TEXT_PIPELINE_TAGS
            ):
                continue
            found_text_models.append(found_model)
            if len(found_text_models) == SEARCH_RESULTS_SHOWN:
                break

        usable_memory_per_mac = await self._usable_memory_per_mac()
        requests_at_once = asyncio.Semaphore(SIZE_REQUESTS_AT_ONCE)

        async def weights_size_of(repository_name: str) -> int | None:
            async with requests_at_once:
                return await self._weights_size_from_hugging_face(repository_name, hugging_face_token)

        weights_sizes = await asyncio.gather(
            *(weights_size_of(found_model["id"]) for found_model in found_text_models)
        )

        results: list[HuggingFaceSearchResult] = []
        for found_model, weights_size_in_bytes in zip(found_text_models, weights_sizes, strict=True):
            repository_name = found_model["id"]
            tags = [tag for tag in found_model.get("tags") or [] if isinstance(tag, str)]
            estimated_memory_in_gigabytes = (
                self._estimate_memory_in_gigabytes(weights_size_in_bytes) if weights_size_in_bytes else None
            )
            fit, macs_needed = self._fit_on_the_macs(estimated_memory_in_gigabytes, usable_memory_per_mac)
            results.append(
                HuggingFaceSearchResult(
                    hugging_face_repository=repository_name,
                    downloads=self._whole_number_or_zero(found_model.get("downloads")),
                    likes=self._whole_number_or_zero(found_model.get("likes")),
                    last_modified=self._time_or_none(found_model.get("lastModified")),
                    quantization_bits=self._quantization_bits_from_tags(tags),
                    # Hugging Face says false, "auto" or "manual".
                    is_gated=found_model.get("gated") not in (None, False),
                    is_in_library=repository_name.lower() in repositories_in_library,
                    weights_size_in_bytes=weights_size_in_bytes,
                    estimated_memory_in_gigabytes=estimated_memory_in_gigabytes,
                    fit=fit,
                    macs_needed=macs_needed,
                )
            )
        # sorted keeps Hugging Face's download order within each kind of fit.
        return sorted(results, key=lambda result: FIT_ORDER.index(result.fit))

    async def _weights_size_from_hugging_face(self, repository_name: str, hugging_face_token: str | None) -> int | None:
        """The model's .safetensors files together, or None when Hugging Face does not say (or cannot be reached:
        one model's size is not worth failing the whole search for)."""
        try:
            information = await self.language_model_repository.fetch_hugging_face_model_information(
                repository_name, hugging_face_token
            )
        except ExternalServiceError:
            return None
        if information is None:
            return None
        weights_size_in_bytes = sum(
            sibling.get("size") or 0
            for sibling in information.get("siblings") or []
            if isinstance(sibling, dict)
            and isinstance(sibling.get("rfilename"), str)
            and sibling["rfilename"].endswith(WEIGHTS_FILE_SUFFIX)
            and isinstance(sibling.get("size") or 0, int)
        )
        return weights_size_in_bytes or None

    async def _usable_memory_per_mac(self) -> list[int]:
        """What each Mac has for instances and models: its memory less what is kept for macOS."""
        return [
            node.total_memory_in_gigabytes - node.reserved_memory_in_gigabytes
            for node in await self.node_service.list_nodes()
            if node.total_memory_in_gigabytes > node.reserved_memory_in_gigabytes
        ]

    @staticmethod
    def _fit_on_the_macs(
        estimated_memory_in_gigabytes: int | None, usable_memory_per_mac: list[int]
    ) -> tuple[MacFit, int | None]:
        """Whether a model fits on one Mac, across how many (biggest Macs first), or not at all."""
        if estimated_memory_in_gigabytes is None or not usable_memory_per_mac:
            return MacFit.UNKNOWN, None
        memory_so_far = 0
        for macs_used, usable_memory in enumerate(sorted(usable_memory_per_mac, reverse=True), start=1):
            memory_so_far += usable_memory
            if estimated_memory_in_gigabytes <= memory_so_far:
                return (MacFit.ONE_MAC if macs_used == 1 else MacFit.SEVERAL_MACS), macs_used
        return MacFit.TOO_BIG, None

    @staticmethod
    def _whole_number_or_zero(value: Any) -> int:
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    @staticmethod
    def _time_or_none(value: Any) -> datetime | None:
        if not isinstance(value, str):
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _quantization_bits_from_tags(tags: list[str]) -> int | None:
        for tag in tags:
            match = QUANTIZATION_TAG_PATTERN.match(tag)
            if match:
                return int(match.group(1))
        return None

    async def check_model(self, request: LanguageModelCheckRequest) -> LanguageModelCheckResponse:
        return await self._check(request.hugging_face_repository)

    async def add_model(
        self, request: LanguageModelAddRequest, acting_user: AuthenticatedUser
    ) -> LanguageModelResponse:
        check_result = await self._check(request.hugging_face_repository)
        if not check_result.can_be_added:
            raise InvalidRequestError(" ".join(check_result.problems))

        language_model = await self.language_model_repository.add_model(
            LanguageModel(
                hugging_face_repository=check_result.hugging_face_repository,
                revision=check_result.revision,
                weights_size_in_bytes=check_result.weights_size_in_bytes,
                estimated_memory_in_gigabytes=check_result.estimated_memory_in_gigabytes,
                architecture=check_result.architecture,
                quantization_bits=check_result.quantization_bits,
                context_length=check_result.context_length,
                license=check_result.license,
                is_gated=check_result.is_gated,
                supports_tools=check_result.supports_tools,
                added_by_user_id=acting_user.id,
            )
        )
        await self.audit_log_service.record(
            acting_user,
            AuditAction.LANGUAGE_MODEL_ADDED,
            language_model.id,
            language_model.hugging_face_repository,
            {
                "revision": language_model.revision,
                "estimated_memory_in_gigabytes": language_model.estimated_memory_in_gigabytes,
            },
        )
        # Every Mac that runs language models shows the model at once, waiting until its node-agent picks it up.
        for node in await self.node_service.list_nodes():
            if node.runs_language_models:
                await self.language_model_repository.add_copy(
                    LanguageModelCopy(language_model_id=language_model.id, node_id=node.id, state=CopyState.WAITING)
                )
        copies_by_model = await self._copy_responses_by_model()
        return self._to_response(language_model, acting_user.full_name, acting_user).model_copy(
            update={"copies": copies_by_model.get(language_model.id, [])}
        )

    async def get_model(self, model_id: uuid.UUID, acting_user: AuthenticatedUser) -> LanguageModelResponse:
        """One model of the library, with its copies on the Macs: for the model's own page."""
        language_model = await self.language_model_repository.get_model(model_id)
        if language_model is None:
            raise NotFoundError("Model not found.")
        adder_name = None
        if language_model.added_by_user_id is not None:
            adder_name = (await self.user_service.get_user(language_model.added_by_user_id)).full_name
        copies_by_model = await self._copy_responses_by_model()
        return self._to_response(language_model, adder_name, acting_user).model_copy(
            update={"copies": copies_by_model.get(language_model.id, [])}
        )

    async def remove_model(self, model_id: uuid.UUID, acting_user: AuthenticatedUser) -> None:
        language_model = await self.language_model_repository.get_model(model_id)
        if language_model is None:
            raise NotFoundError("Model not found.")
        if not self._may_remove(language_model, acting_user):
            raise PermissionDeniedError(
                "Only the person who added this model, or someone with language_models.manage, can remove it."
            )
        await self.language_model_repository.delete_model(language_model)
        await self.audit_log_service.record(
            acting_user,
            AuditAction.LANGUAGE_MODEL_REMOVED,
            language_model.id,
            language_model.hugging_face_repository,
        )

    async def get_model_summary(self, model_id: uuid.UUID) -> LanguageModelSummary:
        language_model = await self.language_model_repository.get_model(model_id)
        if language_model is None:
            raise NotFoundError("Model not found.")
        return self._to_summary(language_model)

    async def list_model_summaries(self) -> list[LanguageModelSummary]:
        language_models = await self.language_model_repository.list_models()
        return [self._to_summary(language_model) for language_model in language_models]

    async def learn_tool_support(self, model_id: uuid.UUID) -> bool | None:
        """For a model added before tool support was recorded: reads it from Hugging Face now and keeps it.
        None (unknown) when Hugging Face cannot be asked; it is tried again on the next request."""
        language_model = await self.language_model_repository.get_model(model_id)
        if language_model is None:
            return None
        if language_model.supports_tools is not None:
            return language_model.supports_tools
        hugging_face_token = await self.system_settings_service.get_hugging_face_token()
        try:
            information = await self.language_model_repository.fetch_hugging_face_model_information(
                language_model.hugging_face_repository, hugging_face_token
            )
            file_names = {
                sibling["rfilename"]
                for sibling in (information or {}).get("siblings") or []
                if isinstance(sibling, dict) and isinstance(sibling.get("rfilename"), str)
            }
            supports_tools = await self._read_tool_support(
                language_model.hugging_face_repository, language_model.revision, file_names, hugging_face_token
            )
        except ExternalServiceError:
            return None
        if supports_tools is not None:
            language_model.supports_tools = supports_tools
            await self.language_model_repository.save_model(language_model)
        return supports_tools

    async def _read_tool_support(
        self, repository_name: str, revision: str, file_names: set[str], hugging_face_token: str | None
    ) -> bool | None:
        """Whether the model's chat template has a place for tools. Templates that take them speak of "tools",
        "tool_calls" or the "tool" role; one without them fails (in exo) on a request that brings them.
        None when there is no chat template to read."""
        chat_template: str | None = None
        if CHAT_TEMPLATE_FILE in file_names:
            chat_template = await self.language_model_repository.fetch_hugging_face_text_file(
                repository_name, revision, CHAT_TEMPLATE_FILE, hugging_face_token
            )
        else:
            for file_name in ("chat_template.json", "tokenizer_config.json"):
                if file_name not in file_names:
                    continue
                settings = await self.language_model_repository.fetch_hugging_face_json_file(
                    repository_name, revision, file_name, hugging_face_token
                )
                template = (settings or {}).get("chat_template")
                # Some models have several named templates: [{"name": "default", "template": "..."}].
                if isinstance(template, list):
                    template = " ".join(
                        part.get("template") or "" for part in template if isinstance(part, dict)
                    )
                if isinstance(template, str) and template:
                    chat_template = template
                    break
        if not chat_template:
            return None
        return bool(TOOL_TEMPLATE_PATTERN.search(chat_template))

    async def find_model_by_name(self, name: str) -> LanguageModelSummary | None:
        """The model a request names, as "organisation/model" in any capitals (the gateway's "model")."""
        wanted = name.strip().lower()
        for language_model in await self.language_model_repository.list_models():
            if language_model.hugging_face_repository.lower() == wanted:
                return self._to_summary(language_model)
        return None

    @staticmethod
    def _to_summary(language_model: LanguageModel) -> LanguageModelSummary:
        return LanguageModelSummary(
            id=language_model.id,
            hugging_face_repository=language_model.hugging_face_repository,
            revision=language_model.revision,
            estimated_memory_in_gigabytes=language_model.estimated_memory_in_gigabytes,
            supports_tools=language_model.supports_tools,
            created_at=language_model.created_at,
        )

    async def list_node_ids_with_ready_copy(self, model_id: uuid.UUID) -> set[uuid.UUID]:
        """The Macs that have the whole model on disk, checked: only they can run it."""
        return {
            copy.node_id
            for copy in await self.language_model_repository.list_copies_of_model(model_id)
            if copy.state == CopyState.READY
        }

    # ── Copies on the Macs ──────────────────────────────────────────────────

    async def plan_copies(self, node_id: uuid.UUID, agent_token: str | None) -> CopyPlanResponse:
        """For a Mac's node-agent, with its agent token: the models it should have, and where to get each."""
        this_node = await self.node_service.authenticate_agent(node_id, agent_token)
        language_models = await self.language_model_repository.list_models()
        keep = [
            CopyInstruction(
                hugging_face_repository=language_model.hugging_face_repository,
                revision=language_model.revision,
                source=CopySource.WAIT,
            )
            for language_model in language_models
        ]
        if not this_node.runs_language_models:
            return CopyPlanResponse(copies=[], keep=keep)

        nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
        own_copies = {
            copy.language_model_id: copy
            for copy in await self.language_model_repository.list_copies_on_node_for_update(node_id)
        }
        all_copies = await self.language_model_repository.list_copies()
        instructions: list[CopyInstruction] = []
        for language_model in language_models:
            copy = own_copies.get(language_model.id)
            if copy is None:
                copy = await self.language_model_repository.add_copy(
                    LanguageModelCopy(language_model_id=language_model.id, node_id=node_id, state=CopyState.WAITING)
                )
            other_copies = [
                other_copy
                for other_copy in all_copies
                if other_copy.language_model_id == language_model.id and other_copy.node_id != node_id
            ]
            instruction = await self._choose_source(language_model, copy, other_copies, this_node, nodes_by_id)
            if copy.state != CopyState.READY and instruction.source != CopySource.WAIT:
                copy.source = instruction.source.value
                copy.source_node_id = (
                    self._node_id_of_copy_url(instruction.copy_url, nodes_by_id)
                    if instruction.source == CopySource.MAC
                    else None
                )
                await self.language_model_repository.save_copy(copy)
            instructions.append(instruction)
        return CopyPlanResponse(copies=instructions, keep=keep)

    async def report_copies(self, node_id: uuid.UUID, agent_token: str | None, request: CopyReportRequest) -> None:
        """For a Mac's node-agent, with its agent token: how its copies are going. Unknown models are ignored."""
        await self.node_service.authenticate_agent(node_id, agent_token)
        models_by_repository = {
            language_model.hugging_face_repository: language_model
            for language_model in await self.language_model_repository.list_models()
        }
        own_copies = {
            copy.language_model_id: copy
            for copy in await self.language_model_repository.list_copies_on_node_for_update(node_id)
        }
        for report in request.copies:
            language_model = models_by_repository.get(report.hugging_face_repository)
            if language_model is None:
                continue
            copy = own_copies.get(language_model.id)
            if copy is None:
                copy = await self.language_model_repository.add_copy(
                    LanguageModelCopy(language_model_id=language_model.id, node_id=node_id)
                )
            copy.state = report.state.value
            copy.bytes_done = report.bytes_done
            copy.bytes_total = report.bytes_total
            copy.problem = (report.problem or "")[:LONGEST_PROBLEM_TEXT] or None
            # Saved even when nothing changed, so updated_at says the Mac is still at it.
            copy.updated_at = datetime.now(UTC)
            await self.language_model_repository.save_copy(copy)

    async def _choose_source(
        self,
        language_model: LanguageModel,
        copy: LanguageModelCopy,
        other_copies: list[LanguageModelCopy],
        this_node: NodeResponse,
        nodes_by_id: dict[uuid.UUID, NodeResponse],
    ) -> CopyInstruction:
        instruction = CopyInstruction(
            hugging_face_repository=language_model.hugging_face_repository,
            revision=language_model.revision,
            source=CopySource.HUGGING_FACE,
        )
        if copy.state == CopyState.READY:
            return instruction
        # A copy over Thunderbolt that failed (for example, no cable to that Mac) is downloaded instead.
        copying_failed = copy.state == CopyState.FAILED and copy.source == CopySource.MAC
        if this_node.thunderbolt_address is None or copying_failed:
            return instruction

        def is_reachable(node_id: uuid.UUID) -> bool:
            node = nodes_by_id.get(node_id)
            return (
                node is not None
                and node.status != NodeStatus.OFFLINE
                and node.runs_language_models
                and node.thunderbolt_address is not None
            )

        ready_sources = [
            other_copy
            for other_copy in other_copies
            if other_copy.state == CopyState.READY and is_reachable(other_copy.node_id)
        ]
        if ready_sources:
            first_source = min(ready_sources, key=lambda other: nodes_by_id[other.node_id].name)
            source_node = nodes_by_id[first_source.node_id]
            return await self._copy_from(instruction, source_node)

        now = datetime.now(UTC)
        someone_is_downloading = any(
            other_copy.state == CopyState.DOWNLOADING
            and is_reachable(other_copy.node_id)
            and now - other_copy.updated_at < DOWNLOAD_SILENCE_LIMIT
            for other_copy in other_copies
        )
        if someone_is_downloading:
            return instruction.model_copy(update={"source": CopySource.WAIT})
        # Nobody has it or is getting it: the first Mac by name (of those the cables reach, whose own try has
        # not failed) downloads it, and the others wait to copy it from that one.
        failed_node_ids = {other_copy.node_id for other_copy in other_copies if other_copy.state == CopyState.FAILED}
        candidates = [this_node] + [
            node
            for node in nodes_by_id.values()
            if node.id != this_node.id and is_reachable(node.id) and node.id not in failed_node_ids
        ]
        first_node = min(candidates, key=lambda node: node.name)
        if first_node.id != this_node.id:
            return instruction.model_copy(update={"source": CopySource.WAIT})
        return instruction

    async def _copy_from(self, instruction: CopyInstruction, source_node: NodeResponse) -> CopyInstruction:
        folder_name = instruction.hugging_face_repository.replace("/", "--")
        expires_at = int(time.time()) + COPY_TICKET_LIFETIME_IN_SECONDS
        ticket = await self.node_service.sign_for_node(
            source_node.id, copy_ticket_message(folder_name, instruction.revision, expires_at)
        )
        port = urlsplit(source_node.agent_url).port or 80
        return instruction.model_copy(
            update={
                "source": CopySource.MAC,
                "copy_url": f"http://{source_node.thunderbolt_address}:{port}/language-model-files/{folder_name}",
                "copy_ticket": ticket,
                "copy_ticket_expires_at": expires_at,
            }
        )

    @staticmethod
    def _node_id_of_copy_url(copy_url: str | None, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> uuid.UUID | None:
        host = urlsplit(copy_url or "").hostname
        return next((node.id for node in nodes_by_id.values() if node.thunderbolt_address == host), None)

    async def _copy_responses_by_model(self) -> dict[uuid.UUID, list[LanguageModelCopyResponse]]:
        node_names = {node.id: node.name for node in await self.node_service.list_nodes()}
        copies_by_model: dict[uuid.UUID, list[LanguageModelCopyResponse]] = {}
        for copy in await self.language_model_repository.list_copies():
            copies_by_model.setdefault(copy.language_model_id, []).append(
                LanguageModelCopyResponse(
                    node_id=copy.node_id,
                    node_name=node_names.get(copy.node_id, "—"),
                    state=CopyState(copy.state),
                    source=CopySource(copy.source) if copy.source else None,
                    source_node_name=node_names.get(copy.source_node_id) if copy.source_node_id else None,
                    bytes_done=copy.bytes_done,
                    bytes_total=copy.bytes_total,
                    problem=copy.problem,
                    updated_at=copy.updated_at,
                )
            )
        for copies in copies_by_model.values():
            copies.sort(key=lambda copy: copy.node_name)
        return copies_by_model

    async def get_inference_engine_settings(
        self, node_id: uuid.UUID, agent_token: str | None
    ) -> InferenceEngineSettingsResponse:
        """For the node-agent on a Mac, with its agent token: the secrets exo needs there."""
        await self.node_service.authenticate_agent(node_id, agent_token)
        return InferenceEngineSettingsResponse(
            cluster_key=await self.system_settings_service.get_or_create_inference_engine_cluster_key(),
            hugging_face_token=await self.system_settings_service.get_hugging_face_token() or "",
        )

    # ── Checking a model ────────────────────────────────────────────────────

    async def _check(self, pasted_repository: str) -> LanguageModelCheckResponse:
        repository_name = self._repository_name_from(pasted_repository)
        if not REPOSITORY_NAME_PATTERN.match(repository_name):
            return self._refused(
                repository_name,
                'This is not a Hugging Face model name. It looks like "organisation/model", '
                'for example "mlx-community/Qwen3-4B-4bit".',
            )

        hugging_face_token = await self.system_settings_service.get_hugging_face_token()
        information = await self.language_model_repository.fetch_hugging_face_model_information(
            repository_name, hugging_face_token
        )
        if information is None:
            return self._refused(
                repository_name, f"{repository_name} was not found on Hugging Face, or it is private."
            )
        # Spelled as Hugging Face spells it, whatever capitals were pasted.
        repository_name = information.get("id") or repository_name
        revision = information.get("sha")
        if information.get("disabled"):
            return self._refused(repository_name, f"Hugging Face has disabled {repository_name}.")
        if not revision:
            return self._refused(repository_name, "Hugging Face did not say which revision this is.")

        problems: list[str] = []
        tags = [tag for tag in information.get("tags") or [] if isinstance(tag, str)]
        file_names_and_sizes = {
            sibling["rfilename"]: sibling.get("size") or 0
            for sibling in information.get("siblings") or []
            if isinstance(sibling, dict) and isinstance(sibling.get("rfilename"), str)
        }

        if information.get("library_name") != "mlx" and "mlx" not in tags:
            if "gguf" in tags:
                problems.append(
                    "This model is in GGUF format, for llama.cpp. Trinity runs MLX models: "
                    "look for an MLX version, for example on huggingface.co/mlx-community."
                )
            else:
                problems.append(
                    "This model is not in MLX format, which Trinity runs. Look for an MLX version, "
                    "for example on huggingface.co/mlx-community. Converting models comes later."
                )

        pipeline_tag = information.get("pipeline_tag")
        if pipeline_tag is not None and pipeline_tag not in TEXT_PIPELINE_TAGS:
            problems.append(f"This is a {pipeline_tag} model. Trinity runs chat and text models for now.")

        weights_file_names = [name for name in file_names_and_sizes if name.endswith(WEIGHTS_FILE_SUFFIX)]
        weights_size_in_bytes = sum(file_names_and_sizes[name] for name in weights_file_names)
        if not weights_file_names or weights_size_in_bytes <= 0:
            problems.append("This model has no .safetensors weights.")
        if any(name.lower().endswith(PICKLE_FILE_SUFFIXES) for name in file_names_and_sizes):
            problems.append(
                "This model has pickle files (.bin, .pt, .pth, .ckpt or .pkl), which can run code when "
                "they are loaded. Trinity only takes models whose files are .safetensors."
            )
        if any(name.endswith(".py") for name in file_names_and_sizes):
            problems.append("This model brings its own Python code, which Trinity does not run.")

        is_gated = information.get("gated") not in (None, False)
        configuration = await self.language_model_repository.fetch_hugging_face_json_file(
            repository_name, revision, "config.json", hugging_face_token
        )
        architecture: str | None = None
        quantization_bits: int | None = None
        context_length: int | None = None
        if configuration is None:
            if is_gated:
                problems.append(
                    f"{repository_name} is gated. Accept its terms on huggingface.co with the account of "
                    "Trinity's Hugging Face token, or ask an admin to set one in Settings › System."
                )
            else:
                problems.append("This model has no config.json, so Trinity cannot tell how to run it.")
        else:
            if configuration.get("auto_map"):
                problems.append("This model brings its own Python code (auto_map), which Trinity does not run.")
            architecture = self._text_or_none(configuration.get("model_type"))
            if architecture is None:
                problems.append("This model's config.json does not say which architecture it is.")
            quantization_bits = self._quantization_bits_from(configuration)
            context_length = self._context_length_from(configuration)

        estimated_memory_in_gigabytes = (
            self._estimate_memory_in_gigabytes(weights_size_in_bytes) if weights_size_in_bytes > 0 else None
        )
        fits_on_one_mac: bool | None = None
        if estimated_memory_in_gigabytes is not None:
            usable_memory_per_mac = await self._usable_memory_per_mac()
            if usable_memory_per_mac:
                fits_on_one_mac = estimated_memory_in_gigabytes <= max(usable_memory_per_mac)
                if estimated_memory_in_gigabytes > sum(usable_memory_per_mac):
                    problems.append(
                        f"This model needs about {estimated_memory_in_gigabytes} GB of memory; all the Macs "
                        f"together have {sum(usable_memory_per_mac)} GB. Choose a smaller or more quantized version."
                    )

        supports_tools = (
            await self._read_tool_support(repository_name, revision, set(file_names_and_sizes), hugging_face_token)
            if configuration is not None
            else None
        )

        if await self.language_model_repository.find_model_by_repository(repository_name) is not None:
            problems.append(f"{repository_name} is already in the library.")

        return LanguageModelCheckResponse(
            hugging_face_repository=repository_name,
            can_be_added=not problems,
            problems=problems,
            revision=revision,
            weights_size_in_bytes=weights_size_in_bytes or None,
            estimated_memory_in_gigabytes=estimated_memory_in_gigabytes,
            architecture=architecture,
            quantization_bits=quantization_bits,
            context_length=context_length,
            license=self._license_from(information, tags),
            is_gated=is_gated,
            supports_tools=supports_tools,
            fits_on_one_mac=fits_on_one_mac,
        )

    @staticmethod
    def _repository_name_from(pasted_repository: str) -> str:
        """ "https://huggingface.co/mlx-community/Qwen3-4B-4bit/tree/main" becomes "mlx-community/Qwen3-4B-4bit"."""
        repository_name = HUGGING_FACE_ADDRESS_PREFIX.sub("", pasted_repository.strip())
        repository_name = PAGE_SUFFIX_PATTERN.sub("", repository_name)
        return repository_name.strip("/")

    @staticmethod
    def _refused(repository_name: str, problem: str) -> LanguageModelCheckResponse:
        return LanguageModelCheckResponse(
            hugging_face_repository=repository_name, can_be_added=False, problems=[problem]
        )

    @staticmethod
    def _estimate_memory_in_gigabytes(weights_size_in_bytes: int) -> int:
        weights_in_gigabytes = weights_size_in_bytes / BYTES_IN_A_GIGABYTE
        return math.ceil(weights_in_gigabytes * (1 + MEMORY_OVERHEAD_FRACTION) + MEMORY_FOR_CONVERSATIONS_IN_GIGABYTES)

    @staticmethod
    def _quantization_bits_from(configuration: dict[str, Any]) -> int | None:
        # MLX writes "quantization"; Hugging Face's own format writes "quantization_config".
        for key in ("quantization", "quantization_config"):
            quantization = configuration.get(key)
            if isinstance(quantization, dict) and isinstance(quantization.get("bits"), int):
                return quantization["bits"]
        return None

    @staticmethod
    def _context_length_from(configuration: dict[str, Any]) -> int | None:
        # Models that also take images keep the language part's settings under "text_config".
        for settings in (configuration, configuration.get("text_config")):
            if isinstance(settings, dict) and isinstance(settings.get("max_position_embeddings"), int):
                return settings["max_position_embeddings"]
        return None

    @staticmethod
    def _license_from(information: dict[str, Any], tags: list[str]) -> str | None:
        card_data = information.get("cardData")
        if isinstance(card_data, dict) and isinstance(card_data.get("license"), str):
            return card_data["license"]
        for tag in tags:
            if tag.startswith("license:"):
                return tag.removeprefix("license:")
        return None

    @staticmethod
    def _text_or_none(value: Any) -> str | None:
        return value if isinstance(value, str) and value else None

    # ── Responses ───────────────────────────────────────────────────────────

    @staticmethod
    def _may_remove(language_model: LanguageModel, acting_user: AuthenticatedUser) -> bool:
        if acting_user.has_permission(PermissionKey.LANGUAGE_MODELS_MANAGE):
            return True
        return language_model.added_by_user_id == acting_user.id and acting_user.has_permission(
            PermissionKey.LANGUAGE_MODELS_ADD
        )

    def _to_response(
        self, language_model: LanguageModel, added_by_full_name: str | None, acting_user: AuthenticatedUser
    ) -> LanguageModelResponse:
        return LanguageModelResponse(
            id=language_model.id,
            hugging_face_repository=language_model.hugging_face_repository,
            revision=language_model.revision,
            weights_size_in_bytes=language_model.weights_size_in_bytes,
            estimated_memory_in_gigabytes=language_model.estimated_memory_in_gigabytes,
            architecture=language_model.architecture,
            quantization_bits=language_model.quantization_bits,
            context_length=language_model.context_length,
            license=language_model.license,
            is_gated=language_model.is_gated,
            supports_tools=language_model.supports_tools,
            added_by_user_id=language_model.added_by_user_id,
            added_by_full_name=added_by_full_name,
            can_be_removed_by_me=self._may_remove(language_model, acting_user),
            created_at=language_model.created_at,
        )


def copy_ticket_message(folder_name: str, revision: str, expires_at: int) -> str:
    """What a copy ticket signs. The node-agent builds the same text to check it (language_model_files)."""
    return f"copy:{folder_name}:{revision}:{expires_at}"
