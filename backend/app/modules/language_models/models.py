"""Database table for the language model library. Only this module uses it."""

import uuid

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, text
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
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
