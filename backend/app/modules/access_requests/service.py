"""Business rules for access requests: anyone may ask for an account, reviewers approve or reject.

Other modules call this service. They never use this module's repository or models directly.
Uses UserService to create the account on approval, and AuditLogService; neither uses this service, so there is no loop.
"""

import uuid
from datetime import UTC, datetime

from app.core.errors import ConflictError, NotFoundError
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.access_requests.models import AccessRequest
from app.modules.access_requests.repository import AccessRequestRepository
from app.modules.access_requests.schemas import (
    AccessRequestApprovalResponse,
    AccessRequestCreateRequest,
    AccessRequestResponse,
    AccessRequestStatus,
)
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService


class AccessRequestService:
    def __init__(
        self,
        access_request_repository: AccessRequestRepository,
        user_service: UserService,
        audit_log_service: AuditLogService,
    ) -> None:
        self.access_request_repository = access_request_repository
        self.user_service = user_service
        self.audit_log_service = audit_log_service

    async def submit_request(self, request: AccessRequestCreateRequest) -> None:
        """Always looks the same to the person asking, so the form cannot reveal who has an account.

        Nothing is stored when the email already has an account or an open request.
        """
        if await self.user_service.has_account(request.email):
            return
        if await self.access_request_repository.get_pending_request_by_email(request.email) is not None:
            return
        try:
            await self.access_request_repository.add_request(
                AccessRequest(email=request.email, full_name=request.full_name, reason=request.reason)
            )
        except ConflictError:
            # Sent twice at the same moment: the first one is kept.
            return

    async def list_requests(self, status: AccessRequestStatus | None) -> list[AccessRequestResponse]:
        access_requests = await self.access_request_repository.list_requests(status)
        return [AccessRequestResponse.model_validate(access_request) for access_request in access_requests]

    async def approve_request(
        self, access_request_id: uuid.UUID, role_id: uuid.UUID, reviewer: AuthenticatedUser
    ) -> AccessRequestApprovalResponse:
        """Creates the account with the chosen role and returns the invite link for the reviewer to send."""
        access_request = await self._get_pending_request_or_raise(access_request_id)
        invite = await self.user_service.create_invited_user(
            access_request.email, access_request.full_name, role_id, invited_by=reviewer
        )
        self._mark_reviewed(access_request, AccessRequestStatus.APPROVED, reviewer)
        access_request.created_user_id = invite.user.id
        await self.access_request_repository.save_request(access_request)
        await self.audit_log_service.record(
            reviewer, AuditAction.ACCESS_REQUEST_APPROVED, access_request.id, access_request.email,
            {"role": invite.user.role_name},
        )
        return AccessRequestApprovalResponse(
            access_request=AccessRequestResponse.model_validate(access_request),
            user=invite.user,
            invite_link=invite.invite_link,
        )

    async def reject_request(self, access_request_id: uuid.UUID, reviewer: AuthenticatedUser) -> AccessRequestResponse:
        access_request = await self._get_pending_request_or_raise(access_request_id)
        self._mark_reviewed(access_request, AccessRequestStatus.REJECTED, reviewer)
        await self.access_request_repository.save_request(access_request)
        await self.audit_log_service.record(
            reviewer, AuditAction.ACCESS_REQUEST_REJECTED, access_request.id, access_request.email
        )
        return AccessRequestResponse.model_validate(access_request)

    @staticmethod
    def _mark_reviewed(
        access_request: AccessRequest, status: AccessRequestStatus, reviewer: AuthenticatedUser
    ) -> None:
        access_request.status = status.value
        access_request.reviewed_by_user_id = reviewer.id
        access_request.reviewed_at = datetime.now(UTC)

    async def _get_pending_request_or_raise(self, access_request_id: uuid.UUID) -> AccessRequest:
        access_request = await self.access_request_repository.get_request_by_id(access_request_id)
        if access_request is None:
            raise NotFoundError("Access request not found.")
        if access_request.status != AccessRequestStatus.PENDING:
            raise ConflictError(f"This request was already {access_request.status}.")
        return access_request
