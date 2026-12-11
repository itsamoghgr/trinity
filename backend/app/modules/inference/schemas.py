"""Request and response shapes for the language models loaded on the Macs."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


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
