"""Request and response shapes for roles and permissions, and the fixed list of permissions.

Other modules may use these shapes and constants; they never use this module's models or repository.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ADMIN_ROLE_NAME = "admin"
EMPLOYEE_ROLE_NAME = "employee"


class PermissionKey(StrEnum):
    """Every permission that exists. Admins choose which roles and users get them, but cannot add new ones.

    Adding a permission here also needs a migration that inserts it into the permissions table.
    """

    INSTANCES_CREATE = "instances.create"
    INSTANCES_VIEW_ALL = "instances.view_all"
    INSTANCES_MANAGE_ALL = "instances.manage_all"
    INSTANCE_IMAGES_MANAGE = "instance_images.manage"
    ACCESS_REQUESTS_REVIEW = "access_requests.review"
    USERS_VIEW = "users.view"
    USERS_MANAGE = "users.manage"
    ROLES_MANAGE = "roles.manage"
    QUOTAS_MANAGE = "quotas.manage"
    NODES_VIEW = "nodes.view"
    NODES_MANAGE = "nodes.manage"
    AUDIT_LOGS_VIEW = "audit_logs.view"
    LANGUAGE_MODELS_USE = "language_models.use"
    LANGUAGE_MODELS_ADD = "language_models.add"
    LANGUAGE_MODELS_MANAGE = "language_models.manage"
    MAC_ACCOUNTS_USE = "mac_accounts.use"
    MAC_ACCOUNTS_MANAGE = "mac_accounts.manage"


RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
NotNegativeNumber = Annotated[int, Field(ge=0)]
PositiveNumberOfDays = Annotated[int, Field(gt=0)]


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: PermissionKey
    description: str


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    is_system_role: bool
    has_no_limits: bool
    default_maximum_instances: int
    default_maximum_cpu_cores: int
    default_maximum_memory_in_gigabytes: int
    default_maximum_disk_in_gigabytes: int
    instance_lifetime_in_days: int | None
    deletion_grace_period_in_days: int
    permission_keys: list[PermissionKey]
    created_at: datetime
    updated_at: datetime


class RoleCreateRequest(BaseModel):
    name: RoleName
    description: str = ""
    has_no_limits: bool = False
    default_maximum_instances: NotNegativeNumber = 3
    default_maximum_cpu_cores: NotNegativeNumber = 8
    default_maximum_memory_in_gigabytes: NotNegativeNumber = 16
    default_maximum_disk_in_gigabytes: NotNegativeNumber = 200
    # Leave empty (null) for instances that never expire.
    instance_lifetime_in_days: PositiveNumberOfDays | None = 30
    deletion_grace_period_in_days: NotNegativeNumber = 7
    permission_keys: list[PermissionKey] = []


class RoleUpdateRequest(BaseModel):
    """Only the fields that are sent are changed. Send instance_lifetime_in_days: null for "never expire"."""

    name: RoleName | None = None
    description: str | None = None
    has_no_limits: bool | None = None
    default_maximum_instances: NotNegativeNumber | None = None
    default_maximum_cpu_cores: NotNegativeNumber | None = None
    default_maximum_memory_in_gigabytes: NotNegativeNumber | None = None
    default_maximum_disk_in_gigabytes: NotNegativeNumber | None = None
    instance_lifetime_in_days: PositiveNumberOfDays | None = None
    deletion_grace_period_in_days: NotNegativeNumber | None = None


class RolePermissionsReplaceRequest(BaseModel):
    permission_keys: list[PermissionKey]
