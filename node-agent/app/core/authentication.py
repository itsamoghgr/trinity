"""Every request to the node-agent must carry this Mac's agent token. Only the backend has it."""

import secrets
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.configuration import Settings, get_settings
from app.core.errors import AuthenticationError

agent_token_reader = HTTPBearer(auto_error=False, description="This Mac's agent token")


def require_agent_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(agent_token_reader)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    if credentials is None or not secrets.compare_digest(credentials.credentials, settings.agent_token):
        raise AuthenticationError("Wrong or missing agent token.")
