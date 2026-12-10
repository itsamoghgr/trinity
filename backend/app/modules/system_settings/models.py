"""Database table for the settings admins change for all of Trinity. Only this module uses it."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SystemSettings(Base):
    """Only ever one row (id 1), made by migration 0014. Each setting is its own column."""

    __tablename__ = "system_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="only_one_row"),
        CheckConstraint(
            "language_model_idle_unload_minutes IS NULL OR language_model_idle_unload_minutes > 0",
            name="language_model_idle_unload_minutes_positive",
        ),
    )
    # eager_defaults: updated_at, which the database fills in, is read back right after saving.
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(primary_key=True, server_default=text("1"))
    # How long a model may go without requests before Trinity unloads it. None: never.
    language_model_idle_unload_minutes: Mapped[int | None]
    # The secret that lets Trinity's Macs form one exo cluster (exo encrypts their traffic with it).
    # Made the first time a Mac asks; handed only to Macs, never shown in the portal.
    inference_engine_cluster_key: Mapped[str | None]
    # For gated models: Hugging Face reads and downloads go with it. Set in Settings › System, never shown again.
    hugging_face_token: Mapped[str | None]
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
