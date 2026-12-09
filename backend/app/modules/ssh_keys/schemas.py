"""Request and response shapes for SSH public keys."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

KeyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PublicKeyLine = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16_000)]


class SshKeyCreateRequest(BaseModel):
    name: KeyName
    public_key: PublicKeyLine


class SshKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    public_key: str
    fingerprint: str
    key_type: str
    created_at: datetime
