"""Shapes for authentication: the checked contents of a login token, and generated links."""

import uuid

from pydantic import BaseModel


class AccessTokenClaims(BaseModel):
    """What a valid Supabase Auth login token tells us about the caller."""

    user_id: uuid.UUID
    email: str | None
    session_id: uuid.UUID | None
    # "aal1" after a password, "aal2" after a password and a 2FA code.
    authentication_assurance_level: str | None


class GeneratedLink(BaseModel):
    """A one-time link from Supabase Auth that the admin copies to the person."""

    user_id: uuid.UUID
    email: str
    link: str
