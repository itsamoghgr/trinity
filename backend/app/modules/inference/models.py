"""Database tables for the language models loaded on the Macs, and the requests to them. Only this module uses them."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class LanguageModelLoad(Base):
    """A model loaded by exo, on one or more Macs. A model is loaded at most once at a time."""

    __tablename__ = "language_model_loads"
    __table_args__ = (CheckConstraint("state IN ('loading', 'ready')", name="state_allowed_values"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    # RESTRICT: a model cannot leave the library while it is loaded.
    language_model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("language_models.id", ondelete="RESTRICT"), unique=True
    )
    # exo's id for it, used to follow and unload it.
    exo_instance_id: Mapped[str] = mapped_column(unique=True)
    state: Mapped[str] = mapped_column(server_default="loading")
    # How exo splits it: "Pipeline" (layers per Mac) or "Tensor" (every layer across the Macs).
    sharding: Mapped[str]
    # How the Macs talk: "MlxRing" (over the network) or "MlxJaccl" (RDMA over Thunderbolt 5).
    instance_kind: Mapped[str]
    # While loading, from exo.
    layers_loaded: Mapped[int | None]
    total_layers: Mapped[int | None]
    loaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    loaded_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # The idle unload counts from here. Requests update it (Step 6: the gateway).
    last_used_at: Mapped[datetime] = mapped_column(server_default=func.now())

    shares: Mapped[list["LanguageModelLoadShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="LanguageModelLoadShare.node_id"
    )


class LanguageModelLoadShare(Base):
    """The memory a loaded model holds on one of its Macs. Also counted in that Mac's
    language_model_memory_in_gigabytes, and given back there when the model is unloaded."""

    __tablename__ = "language_model_load_shares"
    __table_args__ = (CheckConstraint("memory_in_gigabytes > 0", name="memory_in_gigabytes_positive"),)

    load_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("language_model_loads.id", ondelete="CASCADE"), primary_key=True
    )
    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), primary_key=True, index=True)
    memory_in_gigabytes: Mapped[int]


class LanguageModelRequest(Base):
    """One request to the gateway (/v1): who, with which key, to which model, and what it cost."""

    __tablename__ = "language_model_requests"
    __table_args__ = (
        CheckConstraint("outcome IN ('answered', 'failed', 'cancelled')", name="outcome_allowed_values"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    # None for requests from the portal (a login, not a key), or when the key was revoked since.
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("api_keys.id", ondelete="SET NULL"))
    language_model_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("language_models.id", ondelete="SET NULL")
    )
    # Kept as well, so the record still says which model after it left the library.
    hugging_face_repository: Mapped[str]
    # answered; failed (exo or a Mac failed); cancelled (the caller went away before the end).
    outcome: Mapped[str]
    # From exo's answer; None when it ended before saying.
    prompt_tokens: Mapped[int | None]
    completion_tokens: Mapped[int | None]
    # From the request arriving to the last byte of the answer, waiting for a load included.
    duration_in_milliseconds: Mapped[int]
    # From the request arriving to the first piece of the answer's text, waiting for a load included. Only for
    # streamed answers that got that far. Speed (tokens per second) is completion_tokens over the time after it.
    time_to_first_token_in_milliseconds: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
