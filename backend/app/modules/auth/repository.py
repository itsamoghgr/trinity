"""Calls the Supabase Auth admin api over HTTP. Only AuthService uses this repository."""

import uuid
from typing import Any

import httpx

from app.core.configuration import Settings
from app.core.errors import ConflictError, ExternalServiceError

REQUEST_TIMEOUT_IN_SECONDS = 10


class AuthRepository:
    def __init__(self, settings: Settings) -> None:
        self.supabase_auth_url = settings.supabase_auth_url
        self.supabase_service_role_key = settings.supabase_service_role_key

    async def generate_link(self, link_type: str, email: str, redirect_to: str) -> dict[str, Any]:
        """Asks Supabase Auth for a one-time link without sending any email.

        link_type "invite" also creates the account if it does not exist yet.
        """
        return await self._send(
            "POST",
            "/admin/generate_link",
            json={"type": link_type, "email": email, "redirect_to": redirect_to},
        )

    async def create_user(self, email: str, password: str) -> dict[str, Any]:
        """Creates a confirmed account with this password, without sending any email."""
        return await self._send(
            "POST", "/admin/users", json={"email": email, "password": password, "email_confirm": True}
        )

    async def update_user(self, user_id: uuid.UUID, attributes: dict[str, Any]) -> dict[str, Any]:
        return await self._send("PUT", f"/admin/users/{user_id}", json=attributes)

    async def get_user(self, user_id: uuid.UUID) -> dict[str, Any]:
        """The account as Supabase Auth stores it, including "factors" when 2FA is set up."""
        return await self._send("GET", f"/admin/users/{user_id}")

    async def delete_user(self, user_id: uuid.UUID) -> None:
        await self._send("DELETE", f"/admin/users/{user_id}")

    async def _send(self, method: str, path: str, json: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.supabase_service_role_key}",
            "apikey": self.supabase_service_role_key,
        }
        try:
            async with httpx.AsyncClient(
                base_url=self.supabase_auth_url, timeout=REQUEST_TIMEOUT_IN_SECONDS
            ) as client:
                response = await client.request(method, path, json=json, headers=headers)
        except httpx.HTTPError as error:
            raise ExternalServiceError(f"Could not reach Supabase Auth: {error}") from error

        if response.is_success:
            return response.json() if response.content else {}

        message = self._read_error_message(response)
        if response.status_code == 422 and "already" in message.lower():
            raise ConflictError(message)
        raise ExternalServiceError(f"Supabase Auth refused the request ({response.status_code}): {message}")

    @staticmethod
    def _read_error_message(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return response.text
        return body.get("msg") or body.get("message") or body.get("error_description") or str(body)
