"""HTTP endpoints for access requests. Endpoints only call AccessRequestService."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.modules.access_requests.dependencies import get_access_request_service
from app.modules.access_requests.schemas import (
    AccessRequestApprovalResponse,
    AccessRequestApproveRequest,
    AccessRequestCreateRequest,
    AccessRequestResponse,
    AccessRequestStatus,
)
from app.modules.access_requests.service import AccessRequestService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/access-requests", tags=["access_requests"])

AccessRequestServiceDependency = Annotated[AccessRequestService, Depends(get_access_request_service)]
AccessRequestReviewer = Annotated[
    AuthenticatedUser, Depends(require_permission(PermissionKey.ACCESS_REQUESTS_REVIEW))
]


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def submit_request(
    request: AccessRequestCreateRequest, access_request_service: AccessRequestServiceDependency
) -> None:
    """Public: no login. The answer is the same whether or not the email already has an account."""
    await access_request_service.submit_request(request)


@router.get("", response_model=list[AccessRequestResponse])
async def list_requests(
    reviewer: AccessRequestReviewer,
    access_request_service: AccessRequestServiceDependency,
    request_status: Annotated[AccessRequestStatus | None, Query(alias="status")] = None,
):
    return await access_request_service.list_requests(request_status)


@router.post("/{access_request_id}/approve", response_model=AccessRequestApprovalResponse)
async def approve_request(
    access_request_id: uuid.UUID,
    request: AccessRequestApproveRequest,
    reviewer: AccessRequestReviewer,
    access_request_service: AccessRequestServiceDependency,
):
    return await access_request_service.approve_request(access_request_id, request.role_id, reviewer)


@router.post("/{access_request_id}/reject", response_model=AccessRequestResponse)
async def reject_request(
    access_request_id: uuid.UUID, reviewer: AccessRequestReviewer, access_request_service: AccessRequestServiceDependency
):
    return await access_request_service.reject_request(access_request_id, reviewer)
