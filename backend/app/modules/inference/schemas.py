"""Request and response shapes for the language models loaded on the Macs."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel

from app.modules.users.schemas import AuthenticatedUser


class LoadState(StrEnum):
    LOADING = "loading"  # exo is reading it into memory on its Macs
    READY = "ready"  # answers requests


class UnloadReason(StrEnum):
    """Why a model was unloaded, in the audit log."""

    BY_HAND = "by_hand"
    IDLE = "idle"  # nobody used it for the time set in Settings › System
    FAILED = "failed"  # exo could not load or run it
    ENGINE_STOPPED = "engine_stopped"  # exo stopped on one of its Macs (switched off, restarted, Mac offline)


class LanguageModelLoadRequest(BaseModel):
    language_model_id: uuid.UUID


class LoadShareResponse(BaseModel):
    """The memory a loaded model holds on one of its Macs."""

    node_id: uuid.UUID
    node_name: str
    memory_in_gigabytes: int


class LanguageModelLoadResponse(BaseModel):
    id: uuid.UUID
    language_model_id: uuid.UUID
    hugging_face_repository: str
    state: LoadState
    # "Pipeline" (layers per Mac) or "Tensor" (every layer across the Macs).
    sharding: str
    # "MlxRing" (over the network) or "MlxJaccl" (RDMA over Thunderbolt 5).
    instance_kind: str
    layers_loaded: int | None
    total_layers: int | None
    shares: list[LoadShareResponse]
    loaded_by_full_name: str | None
    loaded_at: datetime
    last_used_at: datetime


class RequestOutcome(StrEnum):
    ANSWERED = "answered"
    FAILED = "failed"
    CANCELLED = "cancelled"


class GatewayCaller(BaseModel):
    """Who sent a gateway request: a person, with an API key or logged in to the portal."""

    user: AuthenticatedUser
    # None when logged in to the portal.
    api_key_id: uuid.UUID | None = None


@dataclass
class GatewayAnswer:
    """What the gateway sends back: exo's answer as it streams."""

    status_code: int
    content_type: str
    body: AsyncIterator[bytes]


class UsageScope(StrEnum):
    MINE = "mine"
    EVERYONE = "everyone"  # language_models.manage


class UsageTotals(BaseModel):
    requests: int
    prompt_tokens: int
    completion_tokens: int


class UsageByDay(UsageTotals):
    day: date


class UsageByModel(UsageTotals):
    hugging_face_repository: str


class UsageByPerson(UsageTotals):
    user_id: uuid.UUID | None
    # None when the person's account was removed.
    full_name: str | None
    email: str | None


class UsageResponse(BaseModel):
    """Requests and tokens over the last days_covered days: mine, or everyone's."""

    scope: UsageScope
    days_covered: int
    totals: UsageTotals
    by_day: list[UsageByDay]
    by_model: list[UsageByModel]
    # Only for scope "everyone".
    by_person: list[UsageByPerson]


class MacMemory(BaseModel):
    """How one Mac's memory is split, in GB, for the Models page. Nothing else about the Mac."""

    node_name: str
    is_online: bool
    runs_language_models: bool
    total_in_gigabytes: int
    kept_for_macos_in_gigabytes: int
    instances_in_gigabytes: int
    language_models_in_gigabytes: int
    free_in_gigabytes: int


class ModelSpeedTotals(BaseModel):
    """How fast a model answered, over some requests. Speeds are None while there is nothing to measure."""

    requests: int
    prompt_tokens: int
    completion_tokens: int
    # Answer tokens per second, after the first token: all answer tokens over all the time spent writing them.
    tokens_per_second: float | None
    # The middle value (median), so one request that waited for the model to load does not skew it.
    median_time_to_first_token_in_milliseconds: int | None


class ModelSpeedSummary(ModelSpeedTotals):
    """One model's speed over the last days_covered days, for the Models page."""

    language_model_id: uuid.UUID
    days_covered: int


class ModelSpeedByDay(ModelSpeedTotals):
    day: date


class ModelSpeedResponse(BaseModel):
    """One model's speed and use over the last days_covered days, everyone's requests together."""

    language_model_id: uuid.UUID
    days_covered: int
    totals: ModelSpeedTotals
    by_day: list[ModelSpeedByDay]
