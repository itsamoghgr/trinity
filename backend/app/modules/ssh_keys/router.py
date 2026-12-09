"""HTTP endpoints for the caller's own SSH public keys. Endpoints only call SshKeyService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.ssh_keys.dependencies import get_ssh_key_service
from app.modules.ssh_keys.schemas import SshKeyCreateRequest, SshKeyResponse
from app.modules.ssh_keys.service import SshKeyService
from app.modules.users.dependencies import CurrentUser

router = APIRouter(prefix="/api/ssh-keys", tags=["ssh_keys"])

SshKeyServiceDependency = Annotated[SshKeyService, Depends(get_ssh_key_service)]


@router.get("", response_model=list[SshKeyResponse])
async def list_my_keys(current_user: CurrentUser, ssh_key_service: SshKeyServiceDependency):
    return await ssh_key_service.list_my_keys(current_user.id)


@router.post("", response_model=SshKeyResponse, status_code=status.HTTP_201_CREATED)
async def add_key(
    request: SshKeyCreateRequest, current_user: CurrentUser, ssh_key_service: SshKeyServiceDependency
):
    return await ssh_key_service.add_key(current_user.id, request)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_key(key_id: uuid.UUID, current_user: CurrentUser, ssh_key_service: SshKeyServiceDependency) -> None:
    await ssh_key_service.delete_key(current_user.id, key_id)
