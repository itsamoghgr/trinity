"""HTTP endpoint for people's accounts on this Mac. Endpoints only call MacAccountService.

    GET /mac-accounts   the Trinity accounts on this Mac as macOS has them, and what stops the node-agent
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.authentication import require_agent_token
from app.modules.mac_accounts.dependencies import get_mac_account_service
from app.modules.mac_accounts.schemas import MacAccountSyncRequest
from app.modules.mac_accounts.service import MacAccountService

router = APIRouter(prefix="/mac-accounts", tags=["mac_accounts"], dependencies=[Depends(require_agent_token)])


@router.get("", response_model=MacAccountSyncRequest)
async def get_accounts(mac_account_service: Annotated[MacAccountService, Depends(get_mac_account_service)]):
    return await mac_account_service.build_report()
