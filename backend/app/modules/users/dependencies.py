"""Builds the users repository and service, and the checks other modules put on their endpoints:

    get_current_user                       who is calling (401 without a valid login)
    require_permission(a, b)               caller must have every listed permission (403 otherwise)
    require_any_permission(a, b)           caller must have at least one of them

They live here, not in the auth module, because turning a token into a user with permissions
needs the users module, and the auth module must not depend on users.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import DatabaseSession
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.logging import bind_log_context
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.auth.dependencies import get_auth_service
from app.modules.auth.service import AuthService
from app.modules.roles.dependencies import get_role_service
from app.modules.roles.schemas import PermissionKey
from app.modules.roles.service import RoleService
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService

bearer_token_reader = HTTPBearer(auto_error=False, description="Supabase Auth access token")


def get_user_repository(database_session: DatabaseSession) -> UserRepository:
    return UserRepository(database_session)


def get_user_service(
    user_repository: Annotated[UserRepository, Depends(get_user_repository)],
    role_service: Annotated[RoleService, Depends(get_role_service)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> UserService:
    return UserService(user_repository, role_service, auth_service, audit_log_service)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token_reader)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    user_service: Annotated[UserService, Depends(get_user_service)],
) -> AuthenticatedUser:
    if credentials is None:
        raise AuthenticationError("Log in to continue.")
    token_claims = auth_service.verify_access_token(credentials.credentials)
    if await auth_service.is_missing_second_factor(token_claims):
        raise AuthenticationError("Enter your two-factor code to continue.")
    current_user = await user_service.get_authenticated_user(token_claims)
    # Every line logged for the rest of this request says who asked.
    bind_log_context(user_id=str(current_user.id))
    return current_user


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


def require_permission(*permission_keys: PermissionKey) -> Callable[..., Awaitable[AuthenticatedUser]]:
    async def check_permissions(current_user: CurrentUser) -> AuthenticatedUser:
        missing_permission_keys = set(permission_keys) - current_user.permission_keys
        if missing_permission_keys:
            raise PermissionDeniedError(
                "You do not have permission to do this. Missing: " + ", ".join(sorted(missing_permission_keys))
            )
        return current_user

    return check_permissions


def require_any_permission(*permission_keys: PermissionKey) -> Callable[..., Awaitable[AuthenticatedUser]]:
    async def check_any_permission(current_user: CurrentUser) -> AuthenticatedUser:
        if current_user.permission_keys.isdisjoint(permission_keys):
            raise PermissionDeniedError(
                "You do not have permission to do this. Needs one of: " + ", ".join(sorted(permission_keys))
            )
        return current_user

    return check_any_permission
