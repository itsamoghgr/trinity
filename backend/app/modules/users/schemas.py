"""Request and response shapes for users, quotas and permission overrides."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.modules.roles.schemas import PermissionKey
from app.modules.users.models import PermissionOverrideEffect, UserStatus

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# A simple shape check only; the invite link is what proves the address is real.
EmailAddress = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
]
NotNegativeNumber = Annotated[int, Field(ge=0)]


class AuthenticatedUser(BaseModel):
    """The person making the current request, with everything they are allowed to do."""

    id: uuid.UUID
    email: str
    full_name: str
    status: UserStatus
    role_id: uuid.UUID
    role_name: str
    permission_keys: frozenset[PermissionKey]

    def has_permission(self, permission_key: PermissionKey) -> bool:
        return permission_key in self.permission_keys


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    status: UserStatus
    role_id: uuid.UUID
    role_name: str
    invited_by_user_id: uuid.UUID | None
    disabled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MyProfileResponse(UserResponse):
    permission_keys: list[PermissionKey]


class MyProfileUpdateRequest(BaseModel):
    full_name: FullName


class UserInviteRequest(BaseModel):
    email: EmailAddress
    full_name: FullName
    role_id: uuid.UUID


class UserRoleUpdateRequest(BaseModel):
    role_id: uuid.UUID


class FirstAdminStatusResponse(BaseModel):
    """is_needed: Trinity has no admin yet, so the setup page should be shown."""

    is_needed: bool


class FirstAdminCreateRequest(BaseModel):
    """Sent from the setup page. setup_code comes from the link the install script printed."""

    setup_code: str
    full_name: FullName
    email: EmailAddress
    # Supabase Auth keeps at most 72 bytes of a password.
    password: Annotated[str, StringConstraints(min_length=8, max_length=72)]


class InviteLinkResponse(BaseModel):
    """The admin copies invite_link to the person; it lets them set their password once."""

    user: UserResponse
    invite_link: str


class QuotaValues(BaseModel):
    """Empty (null) means "no limit"."""

    maximum_instances: int | None
    maximum_cpu_cores: int | None
    maximum_memory_in_gigabytes: int | None
    maximum_disk_in_gigabytes: int | None


class QuotaOverrideValues(BaseModel):
    """has_no_limits switches every limit off for this person. Otherwise empty (null) means "use the role's default"."""

    model_config = ConfigDict(from_attributes=True)

    has_no_limits: bool = False
    maximum_instances: NotNegativeNumber | None = None
    maximum_cpu_cores: NotNegativeNumber | None = None
    maximum_memory_in_gigabytes: NotNegativeNumber | None = None
    maximum_disk_in_gigabytes: NotNegativeNumber | None = None


class UserQuotaResponse(BaseModel):
    """effective is what applies; role_defaults is all empty when the role has no limits."""

    effective: QuotaValues
    role_defaults: QuotaValues
    overrides: QuotaOverrideValues


class PermissionOverride(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    permission_key: PermissionKey
    effect: PermissionOverrideEffect


class PermissionOverridesReplaceRequest(BaseModel):
    overrides: list[PermissionOverride]

    @field_validator("overrides")
    @classmethod
    def each_permission_at_most_once(cls, overrides: list[PermissionOverride]) -> list[PermissionOverride]:
        permission_keys = [override.permission_key for override in overrides]
        if len(permission_keys) != len(set(permission_keys)):
            raise ValueError("Each permission can appear only once.")
        return overrides


class EffectivePermissionsResponse(BaseModel):
    role_permission_keys: list[PermissionKey]
    overrides: list[PermissionOverride]
    effective_permission_keys: list[PermissionKey]
