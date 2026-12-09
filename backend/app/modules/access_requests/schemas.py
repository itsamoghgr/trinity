"""Request and response shapes for access requests."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.users.schemas import EmailAddress, FullName, UserResponse

Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class AccessRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class AccessRequestCreateRequest(BaseModel):
    """Sent from the public "Request access" form, without a login."""

    email: EmailAddress
    full_name: FullName
    reason: Reason = ""


class AccessRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    reason: str
    status: AccessRequestStatus
    reviewed_by_user_id: uuid.UUID | None
    reviewed_at: datetime | None
    created_user_id: uuid.UUID | None
    created_at: datetime


class AccessRequestApproveRequest(BaseModel):
    role_id: uuid.UUID


class AccessRequestApprovalResponse(BaseModel):
    """The admin copies invite_link to the person; it lets them set their password once."""

    access_request: AccessRequestResponse
    user: UserResponse
    invite_link: str
