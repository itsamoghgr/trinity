"""HTTP endpoint where the portal in the browser reports its errors, so they reach the same logs as the backend's."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from app.modules.client_logs.dependencies import get_client_log_service
from app.modules.client_logs.schemas import ClientLogRequest
from app.modules.client_logs.service import ClientLogService
from app.modules.users.dependencies import CurrentUser

router = APIRouter(prefix="/api/client-logs", tags=["client_logs"])

ClientLogServiceDependency = Annotated[ClientLogService, Depends(get_client_log_service)]


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def write_report(
    report: ClientLogRequest,
    current_user: CurrentUser,
    client_log_service: ClientLogServiceDependency,
    user_agent: Annotated[str | None, Header()] = None,
) -> None:
    client_log_service.write_report(current_user.id, report, user_agent)
