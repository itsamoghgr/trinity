"""Database queries for access requests. Only AccessRequestService uses this repository."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.modules.access_requests.models import AccessRequest
from app.modules.access_requests.schemas import AccessRequestStatus


class AccessRequestRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def list_requests(self, status: AccessRequestStatus | None) -> list[AccessRequest]:
        query = select(AccessRequest).order_by(AccessRequest.created_at.desc())
        if status is not None:
            query = query.where(AccessRequest.status == status.value)
        return list(await self.database_session.scalars(query))

    async def get_request_by_id(self, access_request_id: uuid.UUID) -> AccessRequest | None:
        return await self.database_session.get(AccessRequest, access_request_id)

    async def get_pending_request_by_email(self, email: str) -> AccessRequest | None:
        return await self.database_session.scalar(
            select(AccessRequest).where(
                AccessRequest.email == email, AccessRequest.status == AccessRequestStatus.PENDING.value
            )
        )

    async def add_request(self, access_request: AccessRequest) -> AccessRequest:
        # A savepoint, so a duplicate (two requests at the same moment) does not spoil the whole transaction.
        try:
            async with self.database_session.begin_nested():
                self.database_session.add(access_request)
        except IntegrityError as error:
            raise ConflictError("There is already an open request for this email.") from error
        return access_request

    async def save_request(self, access_request: AccessRequest) -> None:
        await self.database_session.flush()
