"""Authentication: checking Supabase Auth login tokens, and invite links, bans and deletes in Supabase Auth.

Other modules call this service. They never use AuthRepository directly.
This module depends on no other module.
"""

import time
import uuid

import jwt

from app.core.configuration import Settings
from app.core.errors import AuthenticationError, ExternalServiceError
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import AccessTokenClaims, GeneratedLink

TOKEN_AUDIENCE = "authenticated"
TOKEN_SIGNING_ALGORITHM = "HS256"
# Where the link sends the person after Supabase Auth has checked it: the portal's "set your password" page.
SET_PASSWORD_PAGE_PATH = "/set-password"
# Supabase Auth has no "ban forever"; 100 years is the usual stand-in.
BAN_DURATION_FOREVER = "876000h"
BAN_DURATION_NONE = "none"
# A token that passed the 2FA step says "aal2"; a password alone gives "aal1".
SECOND_FACTOR_ASSURANCE_LEVEL = "aal2"
# Whether someone has 2FA set up is asked from Supabase Auth at most this often per person and process.
SECONDS_TO_REMEMBER_SECOND_FACTOR_SETUP = 60

# user id → (has 2FA set up, monotonic time the answer was fetched)
_second_factor_setup_by_user_id: dict[uuid.UUID, tuple[bool, float]] = {}


class AuthService:
    def __init__(self, auth_repository: AuthRepository, settings: Settings) -> None:
        self.auth_repository = auth_repository
        self.jwt_secret = settings.supabase_jwt_secret
        self.set_password_page_url = settings.site_url.rstrip("/") + SET_PASSWORD_PAGE_PATH

    def verify_access_token(self, access_token: str) -> AccessTokenClaims:
        try:
            claims = jwt.decode(
                access_token,
                self.jwt_secret,
                algorithms=[TOKEN_SIGNING_ALGORITHM],
                audience=TOKEN_AUDIENCE,
                options={"require": ["exp", "sub"]},
            )
        except jwt.ExpiredSignatureError as error:
            raise AuthenticationError("Your session has expired. Log in again.") from error
        except jwt.InvalidTokenError as error:
            raise AuthenticationError("Invalid login token.") from error

        try:
            user_id = uuid.UUID(claims["sub"])
        except ValueError as error:
            raise AuthenticationError("Invalid login token.") from error

        session_id = claims.get("session_id")
        return AccessTokenClaims(
            user_id=user_id,
            email=claims.get("email"),
            session_id=uuid.UUID(session_id) if session_id else None,
            authentication_assurance_level=claims.get("aal"),
        )

    async def generate_invite_link(self, email: str) -> GeneratedLink:
        """Creates the account in Supabase Auth (if needed) and returns a link to set a password."""
        return await self._generate_link("invite", email)

    async def generate_password_setup_link(self, email: str) -> GeneratedLink:
        """For accounts that already accepted an invite: a link to set a new password."""
        return await self._generate_link("recovery", email)

    async def create_account_with_password(self, email: str, password: str) -> uuid.UUID:
        """For the first admin, who chooses their password on the setup page instead of through a link."""
        response = await self.auth_repository.create_user(email, password)
        user_id = response.get("id")
        if not user_id:
            raise ExternalServiceError("Supabase Auth did not return the new account.")
        return uuid.UUID(user_id)

    async def is_missing_second_factor(self, claims: AccessTokenClaims) -> bool:
        """True when the person has 2FA set up but this token only passed the password step.

        Such a token must not be accepted, or a stolen password alone would be enough to use the API.
        """
        if claims.authentication_assurance_level == SECOND_FACTOR_ASSURANCE_LEVEL:
            return False
        return await self._has_second_factor_set_up(claims.user_id)

    async def _has_second_factor_set_up(self, user_id: uuid.UUID) -> bool:
        remembered = _second_factor_setup_by_user_id.get(user_id)
        if remembered is not None and time.monotonic() - remembered[1] < SECONDS_TO_REMEMBER_SECOND_FACTOR_SETUP:
            return remembered[0]
        account = await self.auth_repository.get_user(user_id)
        has_second_factor = any(factor.get("status") == "verified" for factor in account.get("factors") or [])
        _second_factor_setup_by_user_id[user_id] = (has_second_factor, time.monotonic())
        return has_second_factor

    async def ban_user(self, user_id: uuid.UUID) -> None:
        await self.auth_repository.update_user(user_id, {"ban_duration": BAN_DURATION_FOREVER})

    async def unban_user(self, user_id: uuid.UUID) -> None:
        await self.auth_repository.update_user(user_id, {"ban_duration": BAN_DURATION_NONE})

    async def delete_user(self, user_id: uuid.UUID) -> None:
        await self.auth_repository.delete_user(user_id)

    async def _generate_link(self, link_type: str, email: str) -> GeneratedLink:
        response = await self.auth_repository.generate_link(link_type, email, self.set_password_page_url)

        # Supabase Auth returns the user's fields and the link properties side by side.
        link = response.get("action_link") or response.get("properties", {}).get("action_link")
        user_id = response.get("id") or response.get("user", {}).get("id")
        if not link or not user_id:
            raise ExternalServiceError("Supabase Auth did not return a link.")
        return GeneratedLink(user_id=uuid.UUID(user_id), email=email, link=link)
