"""Builds the SSH keys repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.database import DatabaseSession
from app.modules.ssh_keys.repository import SshKeyRepository
from app.modules.ssh_keys.service import SshKeyService


def get_ssh_key_repository(database_session: DatabaseSession) -> SshKeyRepository:
    return SshKeyRepository(database_session)


def get_ssh_key_service(
    ssh_key_repository: Annotated[SshKeyRepository, Depends(get_ssh_key_repository)],
) -> SshKeyService:
    return SshKeyService(ssh_key_repository)
