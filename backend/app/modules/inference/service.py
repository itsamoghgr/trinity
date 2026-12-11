"""Business rules for running language models: loading them with exo, unloading them, and keeping the memory
they hold in step with what exo really runs.

Loading: exo proposes placements (on one Mac, or split across several) only among the Macs that are
switched on, run exo, and have the model on disk. Trinity picks the one with the fewest Macs and takes its
memory on each Mac from the same ledger instances use (NodeService), first come, first served. When no
placement fits, the answer is "busy, try again later". Each Mac's share is exo's figure for the weights
plus room for MLX's working memory and conversations.

Every minute (celery-beat) the loads are compared with exo's own state: a model exo no longer runs (its
Mac was switched off, exo restarted, the Mac went offline) gives its memory back, a model exo failed to load
is unloaded, and a model nobody used for the time set in Settings › System is unloaded.

Other modules call this service. They never use this module's repository or models directly.
This module depends on the audit logs, language models, nodes, system settings and users services.
"""

import asyncio
import json
import math
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import (
    ConflictError,
    ExternalServiceError,
    InvalidRequestError,
    NotFoundError,
    PermissionDeniedError,
    ServiceBusyError,
    gateway_error_body,
)
from app.core.logging import get_logger
from app.modules.audit_logs.schemas import AuditAction, AuditActor
from app.modules.audit_logs.service import AuditLogService
from app.modules.inference.models import LanguageModelLoad, LanguageModelLoadShare, LanguageModelRequest
from app.modules.inference.repository import InferenceRepository
from app.modules.inference.schemas import (
    GatewayAnswer,
    GatewayCaller,
    LanguageModelLoadResponse,
    LoadShareResponse,
    LoadState,
    MacMemory,
    ModelSpeedByDay,
    ModelSpeedResponse,
    ModelSpeedSummary,
    ModelSpeedTotals,
    RequestOutcome,
    UnloadReason,
    UsageByDay,
    UsageByModel,
    UsageByPerson,
    UsageResponse,
    UsageScope,
    UsageTotals,
)
from app.modules.language_models.schemas import LanguageModelSummary
from app.modules.language_models.service import LanguageModelService
from app.modules.nodes.schemas import InferenceEngineAnswer, InferenceEngineState, NodeResponse, NodeStatus
from app.modules.nodes.service import NodeService
from app.modules.roles.schemas import PermissionKey
from app.modules.system_settings.service import SystemSettingsService
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService

logger = get_logger(__name__)

BYTES_IN_A_GIGABYTE = 1024**3
# On top of exo's figure for a Mac's share of the weights: 10% for MLX's own working memory, and 2 GB for
# conversations (the KV cache), like the library's estimate.
MEMORY_OVERHEAD_FRACTION = 0.10
MEMORY_FOR_CONVERSATIONS_IN_GIGABYTES = 2
# exo shows a new instance in its state within moments; until then a missing one is not a lost one.
TIME_FOR_EXO_TO_SHOW_A_NEW_LOAD = timedelta(minutes=2)
# How long exo may take to read a model into memory before it counts as failed.
LONGEST_LOADING_TIME = timedelta(minutes=30)
# A gateway request for a model that is loading waits this long for it, checking exo this often.
LONGEST_WAIT_FOR_A_LOAD_IN_SECONDS = 10 * 60
SECONDS_BETWEEN_LOAD_CHECKS = 2.0
# The usage pages cover this many days.
USAGE_DAYS_COVERED = 30
# The Models page shows each model's speed over this many days; a model's own page over USAGE_DAYS_COVERED.
SPEED_SUMMARY_DAYS_COVERED = 7
# While a model is loading, the portal asks exo how far it is at most this often (per backend process).
SECONDS_BETWEEN_LOADING_CHECKS_FOR_THE_PORTAL = 2.0
# A non-streamed answer is read for its token counts only up to this size.
LONGEST_ANSWER_READ_FOR_USAGE_IN_BYTES = 10 * 1024 * 1024

BUSY_MESSAGE = (
    "Busy: the Macs that have {model} do not have enough free memory for it right now "
    "(instances and other models are using it). Try again later."
)
# A streamed answer that sends nothing for this long is given up on: exo has got stuck (seen when its runner
# crashed on a request and the next request was never run). The first wait is longer: reading a long
# conversation before the first token can take a while on a big model.
LONGEST_WAIT_FOR_THE_FIRST_EVENT_IN_SECONDS = 180
LONGEST_SILENCE_IN_AN_ANSWER_IN_SECONDS = 120
# Roles a chat request may give its messages. OpenAI's newer "developer" is the same as "system" to the models.
MESSAGE_ROLES = {"system", "user", "assistant", "tool"}
RENAMED_MESSAGE_ROLES = {"developer": "system"}
READY_RUNNER_STATUSES = {"RunnerReady", "RunnerRunning"}
FAILED_RUNNER_STATUSES = {"RunnerFailed"}


class InferenceService:
    # When this backend process last asked exo how loading models are going, for the portal (time.monotonic()).
    # Shared by every request this process serves, so open Models pages do not ask exo more often than that.
    last_loading_check_at = 0.0

    def __init__(
        self,
        inference_repository: InferenceRepository,
        language_model_service: LanguageModelService,
        node_service: NodeService,
        system_settings_service: SystemSettingsService,
        user_service: UserService,
        audit_log_service: AuditLogService,
    ) -> None:
        self.inference_repository = inference_repository
        self.language_model_service = language_model_service
        self.node_service = node_service
        self.system_settings_service = system_settings_service
        self.user_service = user_service
        self.audit_log_service = audit_log_service

    async def list_loads(self) -> list[LanguageModelLoadResponse]:
        """What is loaded. A model that is still loading is first checked with exo, so the portal shows its
        progress, and that it is ready, within seconds rather than at the next scheduled check."""
        nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
        await self._follow_loading_loads(nodes_by_id)
        return [await self._to_response(load, nodes_by_id) for load in await self.inference_repository.list_loads()]

    async def _follow_loading_loads(self, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> None:
        if time.monotonic() - InferenceService.last_loading_check_at < SECONDS_BETWEEN_LOADING_CHECKS_FOR_THE_PORTAL:
            return
        loading_loads = await self.inference_repository.list_loading_loads_for_update()
        if not loading_loads:
            return
        InferenceService.last_loading_check_at = time.monotonic()
        exo_state = await self._read_exo_state(nodes_by_id)
        for load in loading_loads:
            # No idle unloading here: a loading model has not been usable yet.
            await self._check(load, nodes_by_id, exo_state, None)

    async def ensure_model_is_not_loaded(self, model_id: uuid.UUID) -> None:
        """Before a model leaves the library."""
        if await self.inference_repository.find_load_of_model(model_id) is not None:
            raise ConflictError("This model is loaded. Unload it first, then remove it.")

    # ── Loading ─────────────────────────────────────────────────────────────

    async def load_model(self, model_id: uuid.UUID, actor: AuditActor) -> LanguageModelLoadResponse:
        language_model = await self.language_model_service.get_model_summary(model_id)
        await self.inference_repository.lock_model_for_loading(model_id)
        if await self.inference_repository.find_load_of_model(model_id) is not None:
            raise ConflictError(f"{language_model.hugging_face_repository} is already loaded.")

        nodes = await self._nodes_that_can_run(model_id)
        if not nodes:
            raise ServiceBusyError(
                f"No Mac can run {language_model.hugging_face_repository} yet. It runs on Macs with language "
                "models switched on, exo running, and the model's copy ready (see the Models page)."
            )
        nodes_by_exo_id = {node.inference_engine.exo_node_id: node for node in nodes}
        asked_node = max(nodes, key=lambda node: node.free_memory_in_gigabytes)
        query = [("model_id", language_model.hugging_face_repository)] + [
            ("node_ids", exo_node_id) for exo_node_id in nodes_by_exo_id
        ]
        answer = await self.node_service.ask_inference_engine(asked_node.id, "GET", "instance/previews", query)

        for placement in self._usable_placements(answer, nodes_by_exo_id):
            memory_by_node = placement["memory_by_node"]
            if not await self.node_service.reserve_language_model_memory(memory_by_node):
                continue
            # If exo refuses, the request fails and its transaction (with the reservation) is rolled back.
            await self.node_service.ask_inference_engine(
                asked_node.id, "POST", "instance", json={"instance": placement["instance"]}
            )
            load = await self.inference_repository.add_load(
                LanguageModelLoad(
                    language_model_id=model_id,
                    exo_instance_id=placement["exo_instance_id"],
                    state=LoadState.LOADING.value,
                    sharding=placement["sharding"],
                    instance_kind=placement["instance_kind"],
                    loaded_by_user_id=actor.id if actor else None,
                    shares=[
                        LanguageModelLoadShare(node_id=node_id, memory_in_gigabytes=memory_in_gigabytes)
                        for node_id, memory_in_gigabytes in memory_by_node.items()
                    ],
                )
            )
            nodes_by_id = {node.id: node for node in nodes}
            await self.audit_log_service.record(
                actor,
                AuditAction.LANGUAGE_MODEL_LOADED,
                model_id,
                language_model.hugging_face_repository,
                {
                    "macs": sorted(nodes_by_id[node_id].name for node_id in memory_by_node),
                    "memory_in_gigabytes": sum(memory_by_node.values()),
                    "sharding": placement["sharding"],
                },
            )
            return await self._to_response(load, nodes_by_id)

        raise ServiceBusyError(BUSY_MESSAGE.format(model=language_model.hugging_face_repository))

    async def _nodes_that_can_run(self, model_id: uuid.UUID) -> list[NodeResponse]:
        node_ids_with_copy = await self.language_model_service.list_node_ids_with_ready_copy(model_id)
        return [
            node
            for node in await self.node_service.list_nodes()
            if node.id in node_ids_with_copy
            and node.runs_language_models
            and node.status == NodeStatus.ONLINE
            and node.inference_engine.state == InferenceEngineState.RUNNING
            and node.inference_engine.exo_node_id
        ]

    @staticmethod
    def _usable_placements(answer: dict[str, Any], nodes_by_exo_id: dict[str, NodeResponse]) -> list[dict[str, Any]]:
        """exo's placements that use only the given Macs, best first: the fewest Macs, then RDMA (MlxJaccl)
        and splitting every layer (Tensor), which are faster across Macs connected with Thunderbolt 5."""
        placements: dict[tuple, dict[str, Any]] = {}
        for preview in answer.get("previews") or []:
            instance = preview.get("instance")
            memory_delta_by_node = preview.get("memory_delta_by_node") or {}
            if preview.get("error") or not isinstance(instance, dict) or not memory_delta_by_node:
                continue
            if any(exo_node_id not in nodes_by_exo_id for exo_node_id in memory_delta_by_node):
                continue
            memory_by_node = {
                nodes_by_exo_id[exo_node_id].id: share_in_gigabytes(delta_in_bytes)
                for exo_node_id, delta_in_bytes in memory_delta_by_node.items()
            }
            instance_body = next(iter(instance.values()), {})
            placement = {
                "instance": instance,
                "exo_instance_id": str(instance_body.get("instanceId", "")),
                "sharding": str(preview.get("sharding", "")),
                "instance_kind": str(preview.get("instance_meta", "")),
                "memory_by_node": memory_by_node,
            }
            if not placement["exo_instance_id"]:
                continue
            preference = (
                len(memory_by_node),
                0 if placement["instance_kind"] == "MlxJaccl" else 1,
                0 if placement["sharding"] == "Tensor" else 1,
                sum(memory_by_node.values()),
            )
            placements.setdefault(preference + tuple(sorted(str(node_id) for node_id in memory_by_node)), placement)
        return [placements[key] for key in sorted(placements)]

    # ── Unloading ───────────────────────────────────────────────────────────

    async def unload(self, load_id: uuid.UUID, actor: AuditActor) -> None:
        """Unloads a model by hand: exo frees its memory on every Mac, and the ledger gets it back."""
        load = await self.inference_repository.get_load_for_update(load_id)
        if load is None:
            raise NotFoundError("This model is not loaded.")
        nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
        try:
            await self._ask_exo_to_unload(load, nodes_by_id)
        except ExternalServiceError:
            if await self._exo_still_runs(load, nodes_by_id):
                raise
        await self._forget(load, actor, UnloadReason.BY_HAND)

    async def _ask_exo_to_unload(self, load: LanguageModelLoad, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> None:
        node = self._a_running_node_of(load, nodes_by_id) or self._any_running_node(nodes_by_id)
        if node is None:
            raise ExternalServiceError("No Mac with exo running answers, so the model cannot be unloaded now.")
        await self.node_service.ask_inference_engine(node.id, "DELETE", f"instance/{load.exo_instance_id}")

    async def _exo_still_runs(self, load: LanguageModelLoad, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> bool:
        state = await self._read_exo_state(nodes_by_id)
        return state is None or load.exo_instance_id in (state.get("instances") or {})

    async def _forget(self, load: LanguageModelLoad, actor: AuditActor, reason: UnloadReason) -> None:
        """Gives the load's memory back to its Macs and removes it. exo has already let go of it."""
        language_model = await self.language_model_service.get_model_summary(load.language_model_id)
        await self.node_service.release_language_model_memory(
            {share.node_id: share.memory_in_gigabytes for share in load.shares}
        )
        await self.inference_repository.delete_load(load)
        logger.info("inference.unloaded", model=language_model.hugging_face_repository, reason=reason.value)
        await self.audit_log_service.record(
            actor,
            AuditAction.LANGUAGE_MODEL_UNLOADED,
            language_model.id,
            language_model.hugging_face_repository,
            {"reason": reason.value},
        )

    # ── Scheduled checks ────────────────────────────────────────────────────

    async def run_scheduled_checks(self) -> None:
        """Every minute: follows exo's state, and unloads models that failed, lost their exo, or sat idle."""
        loads = await self.inference_repository.list_loads_for_update()
        if not loads:
            return
        nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
        exo_state = await self._read_exo_state(nodes_by_id)
        idle_unload_minutes = await self.system_settings_service.get_language_model_idle_unload_minutes()
        for load in loads:
            await self._check(load, nodes_by_id, exo_state, idle_unload_minutes)

    async def _check(
        self,
        load: LanguageModelLoad,
        nodes_by_id: dict[uuid.UUID, NodeResponse],
        exo_state: dict[str, Any] | None,
        idle_unload_minutes: int | None,
    ) -> None:
        """Brings one load in step with exo: ready, still loading, or unloaded (and forgotten)."""
        now = datetime.now(UTC)
        if self._lost_its_engine(load, nodes_by_id):
            await self._unload_quietly(load, nodes_by_id, UnloadReason.ENGINE_STOPPED)
            return
        if exo_state is None:
            return  # exo could not be asked this time; nothing is concluded from that
        exo_instance = (exo_state.get("instances") or {}).get(load.exo_instance_id)
        if exo_instance is None:
            if now - load.loaded_at > TIME_FOR_EXO_TO_SHOW_A_NEW_LOAD:
                await self._forget(load, None, UnloadReason.ENGINE_STOPPED)
            return
        runner_statuses = self._runner_statuses(exo_instance, exo_state)
        if any(status in FAILED_RUNNER_STATUSES for status, _ in runner_statuses):
            await self._unload_quietly(load, nodes_by_id, UnloadReason.FAILED)
            return
        if runner_statuses and all(status in READY_RUNNER_STATUSES for status, _ in runner_statuses):
            if load.state != LoadState.READY:
                load.state = LoadState.READY.value
                # The idle time counts from when the model became usable.
                load.last_used_at = now
                load.layers_loaded = load.total_layers
        else:
            self._follow_loading_progress(load, runner_statuses)
            if now - load.loaded_at > LONGEST_LOADING_TIME:
                await self._unload_quietly(load, nodes_by_id, UnloadReason.FAILED)
                return
        if (
            load.state == LoadState.READY
            and idle_unload_minutes is not None
            and now - load.last_used_at > timedelta(minutes=idle_unload_minutes)
        ):
            await self._unload_quietly(load, nodes_by_id, UnloadReason.IDLE)
            return
        await self.inference_repository.save_load(load)

    async def _unload_quietly(
        self, load: LanguageModelLoad, nodes_by_id: dict[uuid.UUID, NodeResponse], reason: UnloadReason
    ) -> None:
        """Done by Trinity itself: exo is asked to let go where it can, and the memory is given back either way,
        because a model whose exo stopped holds no memory any more."""
        try:
            await self._ask_exo_to_unload(load, nodes_by_id)
        except ExternalServiceError as error:
            logger.warning("inference.unload_request_failed", exo_instance_id=load.exo_instance_id, error=str(error))
        await self._forget(load, None, reason)

    @staticmethod
    def _lost_its_engine(load: LanguageModelLoad, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> bool:
        """One of its Macs no longer runs exo: switched off, exo restarted or failed, or the Mac went offline."""
        for share in load.shares:
            node = nodes_by_id.get(share.node_id)
            if (
                node is None
                or not node.runs_language_models
                or node.status == NodeStatus.OFFLINE
                or node.inference_engine.state not in {InferenceEngineState.RUNNING, None}
            ):
                return True
        return False

    @staticmethod
    def _runner_statuses(exo_instance: dict[str, Any], exo_state: dict[str, Any]) -> list[tuple[str, dict]]:
        """exo's status of each part of the model (one runner per Mac), as (status name, details)."""
        instance_body = next(iter(exo_instance.values()), {}) if exo_instance else {}
        node_to_runner = (instance_body.get("shardAssignments") or {}).get("nodeToRunner") or {}
        runners = exo_state.get("runners") or {}
        statuses = []
        for runner_id in node_to_runner.values():
            runner = runners.get(runner_id)
            if isinstance(runner, dict) and runner:
                name, details = next(iter(runner.items()))
                statuses.append((name, details if isinstance(details, dict) else {}))
        return statuses

    @staticmethod
    def _follow_loading_progress(load: LanguageModelLoad, runner_statuses: list[tuple[str, dict]]) -> None:
        loading = [details for status, details in runner_statuses if status == "RunnerLoading"]
        if loading:
            load.layers_loaded = sum(int(details.get("layersLoaded") or 0) for details in loading)
            load.total_layers = sum(int(details.get("totalLayers") or 0) for details in loading) or None

    async def _read_exo_state(self, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> dict[str, Any] | None:
        """exo's state, which every Mac in the cluster shares, from the first Mac that answers."""
        for node in nodes_by_id.values():
            if self._runs_exo(node):
                try:
                    return await self.node_service.ask_inference_engine(node.id, "GET", "state")
                except ExternalServiceError as error:
                    logger.warning("inference.state_unreadable", node=node.name, error=str(error))
        return None

    def _a_running_node_of(
        self, load: LanguageModelLoad, nodes_by_id: dict[uuid.UUID, NodeResponse]
    ) -> NodeResponse | None:
        for share in load.shares:
            node = nodes_by_id.get(share.node_id)
            if node is not None and self._runs_exo(node):
                return node
        return None

    def _any_running_node(self, nodes_by_id: dict[uuid.UUID, NodeResponse]) -> NodeResponse | None:
        return next((node for node in nodes_by_id.values() if self._runs_exo(node)), None)

    @staticmethod
    def _runs_exo(node: NodeResponse) -> bool:
        return (
            node.runs_language_models
            and node.status != NodeStatus.OFFLINE
            and node.inference_engine.state == InferenceEngineState.RUNNING
        )

    # ── The gateway (/v1, OpenAI-compatible) ───────────────────────────────

    async def list_gateway_models(self) -> dict[str, Any]:
        """GET /v1/models: the library, as OpenAI lists models. Any of them can be asked for: unloaded ones
        load on the first request."""
        return {
            "object": "list",
            "data": [
                {
                    "id": language_model.hugging_face_repository,
                    "object": "model",
                    "created": int(language_model.created_at.timestamp()),
                    "owned_by": language_model.hugging_face_repository.split("/")[0],
                }
                for language_model in await self.language_model_service.list_model_summaries()
            ],
        }

    async def answer_chat(self, caller: GatewayCaller, request_body: dict[str, Any]) -> GatewayAnswer:
        """POST /v1/chat/completions: loads the model if needed (waiting for it), then passes the request to
        exo on one of its Macs and hands back exo's answer as it streams. Every request is recorded."""
        started_at = time.monotonic()
        model_name = request_body.get("model")
        if not isinstance(model_name, str) or not model_name.strip():
            raise InvalidRequestError('Say which model to use in "model", for example "mlx-community/Qwen3-4B-4bit".')
        language_model = await self.language_model_service.find_model_by_name(model_name)
        if language_model is None:
            raise NotFoundError(f"The model {model_name} is not in Trinity's library. GET /v1/models lists them.")
        # Checked before anything loads or reaches exo: a message the model's chat template cannot take makes
        # exo's runner crash, and after a few such crashes exo stops answering anyone on that model.
        request_body = await self._fit_for_the_model(request_body, language_model)

        load = await self._ready_load_of(language_model, caller)
        load.last_used_at = datetime.now(UTC)
        await self.inference_repository.save_load(load)
        node = self._a_running_node_of(load, {node.id: node for node in await self.node_service.list_nodes()})
        await self.inference_repository.commit()
        if node is None:
            raise ServiceBusyError(f"{language_model.hugging_face_repository} is being moved. Try again in a minute.")

        forwarded_body = {**request_body, "model": language_model.hugging_face_repository}
        answer = await self.node_service.stream_from_inference_engine(node.id, "v1/chat/completions", forwarded_body)
        record = LanguageModelRequest(
            user_id=caller.user.id,
            api_key_id=caller.api_key_id,
            language_model_id=language_model.id,
            hugging_face_repository=language_model.hugging_face_repository,
            outcome=RequestOutcome.FAILED.value,
            duration_in_milliseconds=0,
        )
        if answer.status_code >= 400:
            return await self._pass_on_exo_error(answer, record, started_at)
        return GatewayAnswer(
            status_code=answer.status_code,
            content_type=answer.content_type,
            body=self._pass_on_and_record(
                answer, record, started_at, is_streamed=bool(request_body.get("stream")), load_id=load.id
            ),
        )

    async def _fit_for_the_model(
        self, request_body: dict[str, Any], language_model: LanguageModelSummary
    ) -> dict[str, Any]:
        """The request as exo should get it, or a clear 400 when the model cannot take it: "developer" messages
        become "system" ones; unknown roles are refused; tools are refused for a model whose chat template has
        no place for them."""
        messages = request_body.get("messages")
        if not isinstance(messages, list) or not messages:
            raise InvalidRequestError('Send the conversation in "messages", a list of {"role", "content"}.')
        fitted_messages: list[Any] = []
        for message in messages:
            if not isinstance(message, dict):
                raise InvalidRequestError('Each of "messages" is an object with "role" and "content".')
            role = RENAMED_MESSAGE_ROLES.get(message.get("role"), message.get("role"))
            if role not in MESSAGE_ROLES:
                raise InvalidRequestError(
                    f'A message has the role "{message.get("role")}"; messages can be system, user, assistant '
                    "or tool."
                )
            fitted_messages.append({**message, "role": role})

        uses_tools = bool(request_body.get("tools")) or any(
            message["role"] == "tool" or message.get("tool_calls") for message in fitted_messages
        )
        if uses_tools:
            supports_tools = language_model.supports_tools
            if supports_tools is None:
                supports_tools = await self.language_model_service.learn_tool_support(language_model.id)
                # Kept even though this request may be refused just below (a refusal rolls the request back).
                await self.inference_repository.commit()
            if supports_tools is False:
                raise InvalidRequestError(
                    f"{language_model.hugging_face_repository} does not support tools (function calling): its chat "
                    "template has no place for them. Choose a model that does, such as a Qwen3 model, or send the "
                    "request without tools."
                )
        return {**request_body, "messages": fitted_messages}

    async def _ready_load_of(self, language_model: LanguageModelSummary, caller: GatewayCaller) -> LanguageModelLoad:
        """The model's load once exo has it ready: loaded now if it was not (anyone with
        language_models.use may cause that), and waited for, up to 10 minutes."""
        load = await self.inference_repository.find_load_of_model(language_model.id)
        if load is None:
            try:
                await self.load_model(language_model.id, caller.user)
            except ConflictError:
                pass  # someone else's request loaded it a moment ago
            # Seen by everyone from now on, and the Macs' rows are unlocked while this request waits.
            await self.inference_repository.commit()
            load = await self.inference_repository.find_load_of_model(language_model.id)

        deadline = time.monotonic() + LONGEST_WAIT_FOR_A_LOAD_IN_SECONDS
        while True:
            if load is None:
                raise ServiceBusyError(
                    f"{language_model.hugging_face_repository} could not be loaded: exo failed, or one of its "
                    "Macs stopped. Try again later; if it keeps failing, ask an admin to check the Macs."
                )
            if load.state == LoadState.READY:
                return load
            if time.monotonic() > deadline:
                raise ServiceBusyError(
                    f"{language_model.hugging_face_repository} is still loading. Try again in a few minutes."
                )
            await asyncio.sleep(SECONDS_BETWEEN_LOAD_CHECKS)
            load = await self.inference_repository.get_load_for_update(load.id)
            if load is not None and load.state != LoadState.READY:
                nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
                await self._check(load, nodes_by_id, await self._read_exo_state(nodes_by_id), None)
                load = await self.inference_repository.find_load_of_model(language_model.id)
            await self.inference_repository.commit()

    async def _pass_on_exo_error(
        self, answer: InferenceEngineAnswer, record: LanguageModelRequest, started_at: float
    ) -> GatewayAnswer:
        text = b""
        async for chunk in answer.body:
            text += chunk
        try:
            message = str(json.loads(text).get("detail") or text.decode(errors="replace"))
        except (ValueError, AttributeError):
            message = text.decode(errors="replace") or "exo did not answer."
        record.duration_in_milliseconds = elapsed_milliseconds(started_at)
        await self.inference_repository.record_request(record)
        body = json.dumps(gateway_error_body(answer.status_code, f"exo: {message[:1000]}")).encode()

        async def error_body() -> AsyncIterator[bytes]:
            yield body

        return GatewayAnswer(status_code=answer.status_code, content_type="application/json", body=error_body())

    async def _pass_on_and_record(
        self,
        answer: InferenceEngineAnswer,
        record: LanguageModelRequest,
        started_at: float,
        is_streamed: bool,
        load_id: uuid.UUID,
    ) -> AsyncIterator[bytes]:
        """Hands on exo's answer as it arrives, reading the token counts from it on the way, then records the
        request: answered, failed (the answer broke off), or cancelled (the caller went away).

        A streamed answer that goes silent too long, or ends without a word or a finish, means exo is in
        trouble on this model: the caller gets an error event, and the model is unloaded so the next request
        loads it afresh instead of waiting on a stuck exo."""
        usage_reader = UsageReader(is_streamed)
        exo_got_stuck = False
        # Silence is counted from the last event, so keep-alive pings alone do not hide a stuck exo.
        last_event_at = time.monotonic()
        events_seen = 0
        try:
            chunks = aiter(answer.body)
            while True:
                if not is_streamed:
                    silence_limit = None  # a whole answer comes at once, when it is done
                elif usage_reader.event_count:
                    silence_limit = LONGEST_SILENCE_IN_AN_ANSWER_IN_SECONDS
                else:
                    silence_limit = LONGEST_WAIT_FOR_THE_FIRST_EVENT_IN_SECONDS
                time_left = None if silence_limit is None else silence_limit - (time.monotonic() - last_event_at)
                try:
                    if time_left is not None and time_left <= 0:
                        raise TimeoutError
                    chunk = await asyncio.wait_for(anext(chunks), timeout=time_left)
                except StopAsyncIteration:
                    break
                except TimeoutError:
                    exo_got_stuck = True
                    logger.warning(
                        "inference.answer_went_silent", model=record.hugging_face_repository, seconds=silence_limit
                    )
                    yield self._error_event(
                        f"exo stopped answering on {record.hugging_face_repository} for {silence_limit} seconds. "
                        "Trinity unloads it so it loads afresh: send the message again."
                    )
                    break
                usage_reader.feed(chunk)
                if usage_reader.event_count > events_seen:
                    events_seen = usage_reader.event_count
                    last_event_at = time.monotonic()
                if record.time_to_first_token_in_milliseconds is None and usage_reader.has_seen_text:
                    record.time_to_first_token_in_milliseconds = elapsed_milliseconds(started_at)
                yield chunk
            usage_reader.read_the_rest()
            if not exo_got_stuck and is_streamed and not usage_reader.has_seen_text and not usage_reader.has_finished:
                # exo ended the answer without a word and without saying it was done: its runner failed.
                exo_got_stuck = True
                logger.warning("inference.answer_was_empty", model=record.hugging_face_repository)
                yield self._error_event(
                    f"exo failed on {record.hugging_face_repository} without answering. Trinity unloads it so it "
                    "loads afresh: send the message again."
                )
            if not exo_got_stuck:
                record.outcome = RequestOutcome.ANSWERED.value
        except (asyncio.CancelledError, GeneratorExit):
            record.outcome = RequestOutcome.CANCELLED.value
            raise
        except ExternalServiceError as error:
            logger.warning("inference.answer_broke_off", model=record.hugging_face_repository, error=error.message)
        finally:
            await answer.body.aclose()
            usage = usage_reader.usage()
            record.prompt_tokens = usage.get("prompt_tokens")
            record.completion_tokens = usage.get("completion_tokens")
            record.duration_in_milliseconds = elapsed_milliseconds(started_at)
            try:
                await self.inference_repository.record_request(record)
            except Exception:
                logger.exception("inference.request_not_recorded", model=record.hugging_face_repository)
            if exo_got_stuck:
                await self._unload_stuck_model(load_id)

    @staticmethod
    def _error_event(message: str) -> bytes:
        """An error in the middle of a streamed answer, as OpenAI sends one (the portal's chat shows it)."""
        return f"data: {json.dumps(gateway_error_body(503, message))}\n\n".encode()

    async def _unload_stuck_model(self, load_id: uuid.UUID) -> None:
        """Unloads a model whose exo stopped answering, so its next request loads it afresh. Never raises: the
        answer is already over, and the scheduled checks clean up anything left."""
        try:
            load = await self.inference_repository.get_load_for_update(load_id)
            if load is not None:
                nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
                await self._unload_quietly(load, nodes_by_id, UnloadReason.FAILED)
            await self.inference_repository.commit()
        except Exception:
            logger.exception("inference.stuck_model_not_unloaded", load_id=str(load_id))

    # ── Usage and memory, for the portal ────────────────────────────────────

    async def get_usage(self, current_user: AuthenticatedUser, scope: UsageScope) -> UsageResponse:
        """Requests and tokens over the last 30 days: the caller's own, or (language_models.manage) everyone's."""
        if scope == UsageScope.EVERYONE and PermissionKey.LANGUAGE_MODELS_MANAGE not in current_user.permission_keys:
            raise PermissionDeniedError("Only people with language_models.manage see everyone's usage.")
        since = datetime.now(UTC) - timedelta(days=USAGE_DAYS_COVERED)
        user_id = current_user.id if scope == UsageScope.MINE else None
        by_day = [
            UsageByDay(day=group.date(), requests=requests, prompt_tokens=prompt, completion_tokens=completion)
            for group, requests, prompt, completion in await self.inference_repository.sum_requests(
                since, user_id, "day"
            )
        ]
        by_model = [
            UsageByModel(
                hugging_face_repository=group, requests=requests, prompt_tokens=prompt, completion_tokens=completion
            )
            for group, requests, prompt, completion in await self.inference_repository.sum_requests(
                since, user_id, "model"
            )
        ]
        by_person: list[UsageByPerson] = []
        if scope == UsageScope.EVERYONE:
            for group, requests, prompt, completion in await self.inference_repository.sum_requests(
                since, None, "person"
            ):
                person = await self._find_user(group)
                by_person.append(
                    UsageByPerson(
                        user_id=group,
                        full_name=person.full_name if person else None,
                        email=person.email if person else None,
                        requests=requests,
                        prompt_tokens=prompt,
                        completion_tokens=completion,
                    )
                )
            by_person.sort(key=lambda row: row.prompt_tokens + row.completion_tokens, reverse=True)
        by_model.sort(key=lambda row: row.prompt_tokens + row.completion_tokens, reverse=True)
        return UsageResponse(
            scope=scope,
            days_covered=USAGE_DAYS_COVERED,
            totals=UsageTotals(
                requests=sum(row.requests for row in by_day),
                prompt_tokens=sum(row.prompt_tokens for row in by_day),
                completion_tokens=sum(row.completion_tokens for row in by_day),
            ),
            by_day=by_day,
            by_model=by_model,
            by_person=by_person,
        )

    async def list_model_speeds(self) -> list[ModelSpeedSummary]:
        """Each model's speed and requests over the last 7 days, everyone's together, for the Models page."""
        since = datetime.now(UTC) - timedelta(days=SPEED_SUMMARY_DAYS_COVERED)
        return [
            ModelSpeedSummary(
                language_model_id=group, days_covered=SPEED_SUMMARY_DAYS_COVERED, **self._speed_totals(row).model_dump()
            )
            for group, *row in await self.inference_repository.sum_speed(since, None, "model")
        ]

    async def get_model_speed(self, model_id: uuid.UUID) -> ModelSpeedResponse:
        """One model's speed and use per day over the last 30 days, everyone's together, for its own page."""
        await self.language_model_service.get_model_summary(model_id)  # 404 for a model not in the library
        since = datetime.now(UTC) - timedelta(days=USAGE_DAYS_COVERED)
        totals_rows = await self.inference_repository.sum_speed(since, model_id, "model")
        by_day = [
            ModelSpeedByDay(day=group.date(), **self._speed_totals(row).model_dump())
            for group, *row in await self.inference_repository.sum_speed(since, model_id, "day")
        ]
        totals = self._speed_totals(totals_rows[0][1:]) if totals_rows else self._speed_totals((0, 0, 0, 0, 0, None))
        return ModelSpeedResponse(
            language_model_id=model_id, days_covered=USAGE_DAYS_COVERED, totals=totals, by_day=by_day
        )

    @staticmethod
    def _speed_totals(row) -> ModelSpeedTotals:
        requests, prompt_tokens, completion_tokens, measured_tokens, writing_milliseconds, median_first_token = row
        return ModelSpeedTotals(
            requests=requests,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tokens_per_second=(
                round(measured_tokens / (writing_milliseconds / 1000), 1) if writing_milliseconds > 0 else None
            ),
            median_time_to_first_token_in_milliseconds=median_first_token,
        )

    async def get_memory_split(self) -> list[MacMemory]:
        """Each Mac's memory: kept for macOS, held by instances, held by loaded models, and free (first come,
        first served). So people can see why a model is "busy"."""
        return [
            MacMemory(
                node_name=node.name,
                is_online=node.status == NodeStatus.ONLINE,
                runs_language_models=node.runs_language_models,
                total_in_gigabytes=node.total_memory_in_gigabytes,
                kept_for_macos_in_gigabytes=node.reserved_memory_in_gigabytes,
                instances_in_gigabytes=node.allocated_memory_in_gigabytes,
                language_models_in_gigabytes=node.language_model_memory_in_gigabytes,
                free_in_gigabytes=max(0, node.free_memory_in_gigabytes),
            )
            for node in sorted(await self.node_service.list_nodes(), key=lambda node: node.name)
            if node.last_heartbeat_at is not None
        ]

    async def _find_user(self, user_id: uuid.UUID | None):
        if user_id is None:
            return None
        try:
            return await self.user_service.get_user(user_id)
        except NotFoundError:
            return None

    async def _to_response(
        self, load: LanguageModelLoad, nodes_by_id: dict[uuid.UUID, NodeResponse]
    ) -> LanguageModelLoadResponse:
        language_model = await self.language_model_service.get_model_summary(load.language_model_id)
        loaded_by_full_name = None
        if load.loaded_by_user_id is not None:
            loaded_by_full_name = (await self.user_service.get_user(load.loaded_by_user_id)).full_name
        return LanguageModelLoadResponse(
            id=load.id,
            language_model_id=load.language_model_id,
            hugging_face_repository=language_model.hugging_face_repository,
            state=LoadState(load.state),
            sharding=load.sharding,
            instance_kind=load.instance_kind,
            layers_loaded=load.layers_loaded,
            total_layers=load.total_layers,
            shares=[
                LoadShareResponse(
                    node_id=share.node_id,
                    node_name=nodes_by_id[share.node_id].name if share.node_id in nodes_by_id else "—",
                    memory_in_gigabytes=share.memory_in_gigabytes,
                )
                for share in load.shares
            ],
            loaded_by_full_name=loaded_by_full_name,
            loaded_at=load.loaded_at,
            last_used_at=load.last_used_at,
        )


def share_in_gigabytes(weights_share_in_bytes: int) -> int:
    """The memory a model holds on one Mac: exo's figure for its share of the weights, plus overhead."""
    return (
        math.ceil(max(0, weights_share_in_bytes) * (1 + MEMORY_OVERHEAD_FRACTION) / BYTES_IN_A_GIGABYTE)
        + MEMORY_FOR_CONVERSATIONS_IN_GIGABYTES
    )


def elapsed_milliseconds(started_at: float) -> int:
    return int((time.monotonic() - started_at) * 1000)


class UsageReader:
    """Finds the token counts ("usage") in exo's answer as it passes: in the last event of a streamed answer
    (server-sent events, "data: {...}" lines), or in the body of a plain one. For a streamed answer it also
    notices the first piece of text (has_seen_text), for the time to first token."""

    def __init__(self, is_streamed: bool) -> None:
        self.is_streamed = is_streamed
        self.buffer = b""
        self.last_usage: dict[str, Any] = {}
        self.has_seen_text = False
        # "data:" events read so far.
        self.event_count = 0
        # A finish_reason or [DONE]: exo said the answer is complete, even an empty one.
        self.has_finished = False

    def feed(self, chunk: bytes) -> None:
        if not self.is_streamed:
            if len(self.buffer) < LONGEST_ANSWER_READ_FOR_USAGE_IN_BYTES:
                self.buffer += chunk
            return
        self.buffer += chunk
        *lines, self.buffer = self.buffer.split(b"\n")
        for line in lines:
            self._read_event_line(line.strip())

    def read_the_rest(self) -> None:
        """Reads the last line of a streamed answer, when it did not end with a line break."""
        if self.is_streamed:
            self._read_event_line(self.buffer.strip())
            self.buffer = b""

    def usage(self) -> dict[str, Any]:
        if self.is_streamed:
            self.read_the_rest()
        else:
            self._read_usage(self.buffer)
        return {key: value for key, value in self.last_usage.items() if isinstance(value, int)}

    def _read_event_line(self, line: bytes) -> None:
        if not line.startswith(b"data:"):
            return
        self.event_count += 1
        data = line.removeprefix(b"data:").strip()
        if data == b"[DONE]":
            self.has_finished = True
            return
        self._read_usage(data)

    def _read_usage(self, text: bytes) -> None:
        try:
            event = json.loads(text)
            usage = event.get("usage")
        except (ValueError, AttributeError):
            return
        if isinstance(usage, dict):
            self.last_usage = usage
        if self.is_streamed and not self.has_seen_text:
            choices = event.get("choices")
            delta = choices[0].get("delta") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
            if isinstance(delta, dict) and (
                delta.get("content") or delta.get("reasoning_content") or delta.get("tool_calls")
            ):
                self.has_seen_text = True
        if self.is_streamed:
            choices = event.get("choices")
            if isinstance(choices, list) and choices and isinstance(choices[0], dict) and choices[0].get("finish_reason"):
                self.has_finished = True
