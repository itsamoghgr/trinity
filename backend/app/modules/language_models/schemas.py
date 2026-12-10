"""Request and response shapes for the language model library."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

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
