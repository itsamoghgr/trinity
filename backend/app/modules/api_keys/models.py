"""Database table for API keys to the language model gateway. Only this module uses it."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtColumn


class ApiKey(CreatedAtColumn, Base):
    """A person's key for /v1. Revoking a key deletes it."""

    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # What it is for, in the owner's words, for example "VS Code".
    name: Mapped[str]
    # The start of the key, for example "trinity_Ab3x", so people can tell their keys apart.
    visible_prefix: Mapped[str]
    # SHA-256 of the whole key. The key itself is shown once and never stored.
    key_hash: Mapped[str] = mapped_column(unique=True)
    # None: never expires.
    expires_at: Mapped[datetime | None]
    last_used_at: Mapped[datetime | None]
