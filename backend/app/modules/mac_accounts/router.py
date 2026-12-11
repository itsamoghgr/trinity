"""HTTP endpoints for people's own accounts on the Macs. Endpoints only call MacAccountService.

    GET  /api/mac-accounts/me                          my access: username and the Macs to ssh to (any login)
    POST /api/mac-accounts/requests                    ask for access (any login without it)
    GET  /api/mac-accounts/requests                    every request (mac_accounts.manage)
    POST /api/mac-accounts/requests/{id}/approve       gives the person mac_accounts.use (mac_accounts.manage)
    POST /api/mac-accounts/requests/{id}/reject        (mac_accounts.manage)
    GET  /api/mac-accounts                             every account and how it stands on each Mac (mac_accounts.manage)
    POST /api/mac-accounts/{id}/take-away-access       locks the account on every Mac (mac_accounts.manage)
    POST /api/mac-accounts/{id}/delete-files           deletes a locked account now, not after 30 days (mac_accounts.manage)

With a Mac's agent token instead of a login:
    PUT  /api/mac-accounts/sync?node_id=…              the node-agent reports its accounts and gets the plan
    GET  /api/mac-accounts/authorized-keys?node_id=…&username=…   sshd on the Mac, at each login
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import PlainTextResponse

from app.modules.mac_accounts.dependencies import get_mac_account_service
from app.modules.mac_accounts.schemas import (
    MacAccessRequestCreateRequest,
    MacAccessRequestResponse,
    MacAccountOverviewResponse,
    MacAccountSyncRequest,
    MacAccountSyncResponse,
    MyMacAccessResponse,
)
from app.modules.mac_accounts.service import MacAccountService
from app.modules.nodes.dependencies import get_agent_token
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import CurrentUser, require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/mac-accounts", tags=["mac_accounts"])

MacAccountServiceDependency = Annotated[MacAccountService, Depends(get_mac_account_service)]
MacAccountManager = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.MAC_ACCOUNTS_MANAGE))]
AgentToken = Annotated[str | None, Depends(get_agent_token)]


@router.get("/me", response_model=MyMacAccessResponse)
async def get_my_access(current_user: CurrentUser, mac_account_service: MacAccountServiceDependency):
    return await mac_account_service.get_my_access(current_user)


@router.post("/requests", response_model=MacAccessRequestResponse, status_code=status.HTTP_201_CREATED)
async def submit_request(
    request: MacAccessRequestCreateRequest, current_user: CurrentUser, mac_account_service: MacAccountServiceDependency
):
    return await mac_account_service.submit_request(current_user, request)


@router.get("/requests", response_model=list[MacAccessRequestResponse])
async def list_requests(manager: MacAccountManager, mac_account_service: MacAccountServiceDependency):
    return await mac_account_service.list_requests()


@router.post("/requests/{request_id}/approve", response_model=MacAccessRequestResponse)
async def approve_request(
    request_id: uuid.UUID, manager: MacAccountManager, mac_account_service: MacAccountServiceDependency
):
    return await mac_account_service.approve_request(request_id, manager)


@router.post("/requests/{request_id}/reject", response_model=MacAccessRequestResponse)
async def reject_request(
    request_id: uuid.UUID, manager: MacAccountManager, mac_account_service: MacAccountServiceDependency
):
    return await mac_account_service.reject_request(request_id, manager)


# These come before /{mac_account_id}/…, which would otherwise read "sync" and "authorized-keys" as an id.


@router.put("/sync", response_model=MacAccountSyncResponse)
async def sync_node(
    node_id: uuid.UUID,
    report: MacAccountSyncRequest,
    agent_token: AgentToken,
    mac_account_service: MacAccountServiceDependency,
):
    """Called by the node-agent every 30 seconds, with its agent token instead of a user login."""
    return await mac_account_service.sync_node(node_id, agent_token, report)


@router.get("/authorized-keys", response_class=PlainTextResponse)
async def get_authorized_keys(
    node_id: uuid.UUID, username: str, agent_token: AgentToken, mac_account_service: MacAccountServiceDependency
):
    """Called by sshd on a Mac (AuthorizedKeysCommand) when someone logs in to a Trinity account there."""
    return await mac_account_service.build_authorized_keys(node_id, agent_token, username)


@router.get("", response_model=MacAccountOverviewResponse)
async def get_overview(manager: MacAccountManager, mac_account_service: MacAccountServiceDependency):
    return await mac_account_service.get_overview()


@router.post("/{mac_account_id}/take-away-access", status_code=status.HTTP_204_NO_CONTENT)
async def take_away_access(
    mac_account_id: uuid.UUID, manager: MacAccountManager, mac_account_service: MacAccountServiceDependency
) -> None:
    await mac_account_service.take_away_access(mac_account_id, manager)


@router.post("/{mac_account_id}/delete-files", status_code=status.HTTP_204_NO_CONTENT)
async def delete_files_now(
    mac_account_id: uuid.UUID, manager: MacAccountManager, mac_account_service: MacAccountServiceDependency
) -> None:
    await mac_account_service.delete_files_now(mac_account_id, manager)
