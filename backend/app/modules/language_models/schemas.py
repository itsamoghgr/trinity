"""Request and response shapes for the language model library, and its copies on the Macs."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

# What people paste: "mlx-community/Qwen3-4B-4bit" or the model's huggingface.co address.
PastedRepository = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class LanguageModelCheckRequest(BaseModel):
    hugging_face_repository: PastedRepository


class LanguageModelAddRequest(BaseModel):
    hugging_face_repository: PastedRepository


class LanguageModelCheckResponse(BaseModel):
    """What Trinity found out about a Hugging Face model before adding it.

    can_be_added is false when there is at least one problem; each problem says why, in plain words.
    The other fields are filled in as far as the check got.
    """

    hugging_face_repository: str
    can_be_added: bool
    problems: list[str]
    revision: str | None = None
    weights_size_in_bytes: int | None = None
    estimated_memory_in_gigabytes: int | None = None
    architecture: str | None = None
    quantization_bits: int | None = None
    context_length: int | None = None
    license: str | None = None
    is_gated: bool | None = None
    # Compared with the memory the Macs have for instances and models; None while no Mac is registered.
    fits_on_one_mac: bool | None = None


class InferenceEngineSettingsResponse(BaseModel):
    """What the node-agent gives exo on a Mac. Only for Macs, with their agent token: both are secrets."""

    # exo's EXO_LIBP2P_NAMESPACE: only exo installs with the same key form a cluster together.
    cluster_key: str
    # exo's HF_TOKEN, for gated models; empty when Trinity has none.
    hugging_face_token: str


class CopyState(StrEnum):
    WAITING = "waiting"  # for another Mac to finish downloading, to copy from it over Thunderbolt
    DOWNLOADING = "downloading"  # from Hugging Face
    COPYING = "copying"  # from another Mac, over Thunderbolt
    READY = "ready"  # complete, checked, and known to exo
    FAILED = "failed"  # problem says why; tried again later


class CopySource(StrEnum):
    HUGGING_FACE = "hugging_face"
    MAC = "mac"
    # Not yet: another Mac is downloading it, and this one copies from it when it is done.
    WAIT = "wait"


class LanguageModelCopyResponse(BaseModel):
    """A model on one Mac's disk, or on its way there."""

    node_id: uuid.UUID
    node_name: str
    state: CopyState
    source: CopySource | None
    # The Mac it is copied from, when source is "mac".
    source_node_name: str | None
    bytes_done: int
    bytes_total: int | None
    problem: str | None
    updated_at: datetime


class LanguageModelSummary(BaseModel):
    """What other modules need to know about a model in the library."""

    id: uuid.UUID
    hugging_face_repository: str
    revision: str
    estimated_memory_in_gigabytes: int
    created_at: datetime


# ── Messages between the backend and a node-agent ────────────────────────────


class CopyInstruction(BaseModel):
    """One model a Mac should have on disk, and where to get it."""

    hugging_face_repository: str
    revision: str
    source: CopySource
    # For source "mac": the other Mac's node-agent over Thunderbolt, and a ticket it accepts until expires_at.
    copy_url: str | None = None
    copy_ticket: str | None = None
    copy_ticket_expires_at: int | None = None


class CopyPlanResponse(BaseModel):
    """GET /api/language-models/copies/plan: what a Mac should have on disk.

    keep lists every model in the library (name and revision): the node-agent deletes the models it put on
    the Mac that are not in it. A Mac with language models switched off keeps its copies but gets none.
    """

    copies: list[CopyInstruction]
    keep: list[CopyInstruction]


ByteCount = Annotated[int, Field(ge=0)]


class CopyReport(BaseModel):
    hugging_face_repository: str
    state: CopyState
    bytes_done: ByteCount = 0
    bytes_total: ByteCount | None = None
    # Cut short by the backend when long, never refused.
    problem: str | None = None


class CopyReportRequest(BaseModel):
    """PUT /api/language-models/copies/report: how each of the Mac's copies is going."""

    copies: list[CopyReport]


class LanguageModelResponse(BaseModel):
    id: uuid.UUID
    hugging_face_repository: str
    revision: str
    weights_size_in_bytes: int
    estimated_memory_in_gigabytes: int
    architecture: str
    quantization_bits: int | None
    context_length: int | None
    license: str | None
    is_gated: bool
    added_by_user_id: uuid.UUID | None
    # None when the person who added it no longer exists.
    added_by_full_name: str | None
    # People with language_models.manage, and whoever added the model, may remove it.
    can_be_removed_by_me: bool
    created_at: datetime
    # On each Mac with language models switched on (and Macs that kept a copy after being switched off).
    copies: list[LanguageModelCopyResponse] = []
