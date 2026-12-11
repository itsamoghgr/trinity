"""Business rules for API keys to the language model gateway (/v1).

A key is "trinity_" and 43 random characters. Only its SHA-256 hash is stored, so a key cannot be shown
again, only revoked. Anyone with language_models.use makes their own keys, up to 10; people with
language_models.manage see and revoke everyone's. Whether the owner may still use language models is
checked at every request by the gateway (a disabled person or one without the permission is refused).

Other modules call this service. They never use this module's repository or models directly.
This module depends on the audit logs and users services.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.core.errors import AuthenticationError, ConflictError, NotFoundError
from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.schemas import ApiKeyCreatedResponse, ApiKeyCreateRequest, ApiKeyOwner, ApiKeyResponse
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService

KEY_PREFIX = "trinity_"
# Characters of the key shown in lists, prefix included.
VISIBLE_CHARACTERS = len(KEY_PREFIX) + 4
MAXIMUM_KEYS_PER_USER = 10
# last_used_at is written at most this often, so busy keys do not write on every request.
LAST_USED_PRECISION = timedelta(minutes=1)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def looks_like_api_key(token: str) -> bool:
    """Tells API keys from portal logins, which arrive in the same Authorization header."""
    return token.startswith(KEY_PREFIX)


class ApiKeyService:
    def __init__(
        self, api_key_repository: ApiKeyRepository, user_service: UserService, audit_log_service: AuditLogService
    ) -> None:
        self.api_key_repository = api_key_repository
        self.user_service = user_service
        self.audit_log_service = audit_log_service

    async def list_my_keys(self, current_user: AuthenticatedUser) -> list[ApiKeyResponse]:
        api_keys = await self.api_key_repository.list_keys_of_user(current_user.id)
        return [self._to_response(api_key, current_user.full_name) for api_key in api_keys]

    async def list_all_keys(self) -> list[ApiKeyResponse]:
        api_keys = await self.api_key_repository.list_all_keys()
        owner_names = {
            user_id: (await self.user_service.get_user(user_id)).full_name
            for user_id in {api_key.user_id for api_key in api_keys}
        }
        return [self._to_response(api_key, owner_names[api_key.user_id]) for api_key in api_keys]

    async def create_key(self, current_user: AuthenticatedUser, request: ApiKeyCreateRequest) -> ApiKeyCreatedResponse:
        if await self.api_key_repository.count_keys_of_user(current_user.id) >= MAXIMUM_KEYS_PER_USER:
            raise ConflictError(f"You can have at most {MAXIMUM_KEYS_PER_USER} API keys. Revoke one first.")
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        api_key = await self.api_key_repository.add_key(
            ApiKey(
                user_id=current_user.id,
                name=request.name,
                visible_prefix=key[:VISIBLE_CHARACTERS],
                key_hash=hash_key(key),
                expires_at=(
                    datetime.now(UTC) + timedelta(days=request.expires_in_days) if request.expires_in_days else None
                ),
            )
        )
        await self.audit_log_service.record(
            current_user,
            AuditAction.API_KEY_CREATED,
            api_key.id,
            request.name,
            {"expires_at": api_key.expires_at.isoformat() if api_key.expires_at else None},
        )
        return ApiKeyCreatedResponse(**self._to_response(api_key, current_user.full_name).model_dump(), key=key)

    async def revoke_key(self, key_id: uuid.UUID, current_user: AuthenticatedUser) -> None:
        """By its owner, or by someone with language_models.manage. The key stops working at once."""
        api_key = await self.api_key_repository.get_key(key_id)
        is_owner = api_key is not None and api_key.user_id == current_user.id
        can_manage = PermissionKey.LANGUAGE_MODELS_MANAGE in current_user.permission_keys
        if api_key is None or not (is_owner or can_manage):
            # Someone else's key looks the same as a missing one.
            raise NotFoundError("API key not found.")
        details = {} if is_owner else {"owner": (await self.user_service.get_user(api_key.user_id)).email}
        await self.api_key_repository.delete_key(api_key)
        await self.audit_log_service.record(current_user, AuditAction.API_KEY_REVOKED, key_id, api_key.name, details)

    async def find_owner(self, key: str) -> ApiKeyOwner:
        """For the gateway: whose key this is. Raises AuthenticationError when unknown or expired."""
        api_key = await self.api_key_repository.find_key_by_hash(hash_key(key))
        if api_key is None:
            raise AuthenticationError("Unknown API key. It may have been revoked.")
        now = datetime.now(UTC)
        if api_key.expires_at is not None and api_key.expires_at <= now:
            raise AuthenticationError("This API key has expired. Make a new one in the portal.")
        if api_key.last_used_at is None or now - api_key.last_used_at >= LAST_USED_PRECISION:
            api_key.last_used_at = now
            await self.api_key_repository.save_key(api_key)
        return ApiKeyOwner(api_key_id=api_key.id, user_id=api_key.user_id)

    @staticmethod
    def _to_response(api_key: ApiKey, owner_full_name: str | None) -> ApiKeyResponse:
        return ApiKeyResponse(
            id=api_key.id,
            name=api_key.name,
            visible_prefix=api_key.visible_prefix,
            expires_at=api_key.expires_at,
            last_used_at=api_key.last_used_at,
            created_at=api_key.created_at,
            owner_user_id=api_key.user_id,
            owner_full_name=owner_full_name,
        )
