"""Database table for users' SSH public keys. Only this module uses it."""

import uuid

from sqlalchemy import ForeignKey, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtColumn


class SshKey(CreatedAtColumn, Base):
    __tablename__ = "ssh_keys"
    # The same key cannot be added twice by the same person.
    __table_args__ = (UniqueConstraint("user_id", "fingerprint", name="uq_ssh_keys_user_id_fingerprint"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=text("uuidv7()"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    # The whole line, for example "ssh-ed25519 AAAAC3Nza... someone@laptop".
    public_key: Mapped[str]
    # "SHA256:..." — the same value `ssh-keygen -l` shows, so people can recognise their key.
    fingerprint: Mapped[str]
    key_type: Mapped[str]
