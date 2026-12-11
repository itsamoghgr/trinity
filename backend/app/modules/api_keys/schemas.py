"""Request and response shapes for API keys."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

KeyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ApiKeyCreateRequest(BaseModel):
    name: KeyName
    # None: never expires.
    expires_in_days: Literal[30, 90, 365] | None = 90


class ApiKeyResponse(BaseModel):
    id: uuid.UUID
    name: str
    # The start of the key, for example "trinity_Ab3x", to tell keys apart.
    visible_prefix: str
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime
    # For the list of everyone's keys (language_models.manage); the owner otherwise.
    owner_user_id: uuid.UUID
    owner_full_name: str | None = None


class ApiKeyCreatedResponse(ApiKeyResponse):
    """Only in the answer to creating a key: the key itself, shown once."""

    key: str


class ApiKeyOwner(BaseModel):
    """Who a key belongs to, for the gateway."""

    api_key_id: uuid.UUID
    user_id: uuid.UUID
