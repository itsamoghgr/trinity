"""Database tables for the language model library and its copies on the Macs. Only this module uses them."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtColumn


class LanguageModel(CreatedAtColumn, Base):
    """A model from Hugging Face that someone added to the library, checked and pinned to one revision."""

    __tablename__ = "language_models"
    __table_args__ = (
        CheckConstraint("weights_size_in_bytes > 0", name="weights_size_in_bytes_positive"),
        CheckConstraint("estimated_memory_in_gigabytes > 0", name="estimated_memory_in_gigabytes_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    # For example "mlx-community/Qwen3-4B-4bit". Each model is in the library once.
    hugging_face_repository: Mapped[str] = mapped_column(unique=True)
    # The commit it was checked at; every Mac downloads exactly this one.
    revision: Mapped[str]
    weights_size_in_bytes: Mapped[int] = mapped_column(BigInteger)
    # Weights plus room for the conversation (the KV cache); exo works out the exact figure when loading.
    estimated_memory_in_gigabytes: Mapped[int]
    # From the model's config.json, for example "qwen3".
    architecture: Mapped[str]
    # 4 for a 4-bit model; None when the weights are not quantized.
    quantization_bits: Mapped[int | None]
    # The longest conversation the model takes, in tokens, when config.json says.
    context_length: Mapped[int | None]
    # For example "apache-2.0", as the model's page states it.
    license: Mapped[str | None]
    # Gated models need Trinity's Hugging Face token (Settings › System) to download.
    is_gated: Mapped[bool]
    # Whether its chat template takes tools (function calling); None until read (models added before 0023).
    supports_tools: Mapped[bool | None]
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class LanguageModelCopy(Base):
    """A model on one Mac's disk, or on its way there. Every Mac with language models switched on gets a copy
    of every model in the library; its node-agent downloads it or copies it from another Mac, and reports."""

    __tablename__ = "language_model_copies"
    __table_args__ = (
        CheckConstraint(
            "state IN ('waiting', 'downloading', 'copying', 'ready', 'failed')", name="state_allowed_values"
        ),
        CheckConstraint("source IN ('hugging_face', 'mac')", name="source_allowed_values"),
        UniqueConstraint("language_model_id", "node_id"),
    )
    # eager_defaults: updated_at, which the database fills in, is read back right after saving.
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    language_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("language_models.id", ondelete="CASCADE"))
    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    # waiting (for another Mac to finish downloading), downloading (from Hugging Face), copying (from another
    # Mac over Thunderbolt), ready (complete, checked, and known to exo), failed (problem says why).
    state: Mapped[str] = mapped_column(server_default="waiting")
    # Where the files come from: "hugging_face", or "mac" (source_node_id, over Thunderbolt).
    source: Mapped[str | None]
    source_node_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("nodes.id", ondelete="SET NULL"))
    bytes_done: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    bytes_total: Mapped[int | None] = mapped_column(BigInteger)
    problem: Mapped[str | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
