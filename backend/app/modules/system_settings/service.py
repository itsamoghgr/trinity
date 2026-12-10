"""Business rules for the settings admins change for all of Trinity.

Each setting has the permission needed to change it: the language model settings need
language_models.manage. Every logged-in person may read the settings, except the secrets: the exo
cluster key and the Hugging Face token, which only Macs and the language models module get. The portal
only says whether there is a Hugging Face token.

Other modules call this service. They never use this module's repository or models directly.
This module depends on the audit logs service.
"""

import secrets

from app.core.errors import NotFoundError, PermissionDeniedError
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.roles.schemas import PermissionKey
from app.modules.system_settings.models import SystemSettings
from app.modules.system_settings.repository import SystemSettingsRepository
from app.modules.system_settings.schemas import SystemSettingsResponse, SystemSettingsUpdateRequest
from app.modules.users.schemas import AuthenticatedUser

# The permission needed to change each setting.
PERMISSION_TO_CHANGE_SETTING = {
    "language_model_idle_unload_minutes": PermissionKey.LANGUAGE_MODELS_MANAGE,
    "hugging_face_token": PermissionKey.LANGUAGE_MODELS_MANAGE,
}
# Settings whose value never goes to the portal or the audit log: only whether one is set.
SECRET_SETTING_NAMES = {"hugging_face_token"}


class SystemSettingsService:
    def __init__(
        self, system_settings_repository: SystemSettingsRepository, audit_log_service: AuditLogService
    ) -> None:
        self.system_settings_repository = system_settings_repository
        self.audit_log_service = audit_log_service

    async def get_settings(self) -> SystemSettingsResponse:
        return self._to_response(await self._get_settings_row())

    async def get_language_model_idle_unload_minutes(self) -> int | None:
        """How long a model may go without requests before it is unloaded; None: never."""
        return (await self._get_settings_row()).language_model_idle_unload_minutes

    async def get_hugging_face_token(self) -> str | None:
        """For reading gated models on Hugging Face and downloading them on the Macs. None: public models only."""
        return (await self._get_settings_row()).hugging_face_token

    async def get_or_create_inference_engine_cluster_key(self) -> str:
        """The secret every Mac gives exo, so only Trinity's Macs form a cluster. Made on first use."""
        system_settings = await self.system_settings_repository.get_settings_for_update()
        if system_settings is None:
            raise NotFoundError("The system settings are missing. Run the database migrations again.")
        if system_settings.inference_engine_cluster_key is None:
            system_settings.inference_engine_cluster_key = secrets.token_hex(32)
            await self.system_settings_repository.save_settings(system_settings)
        return system_settings.inference_engine_cluster_key

    async def update_settings(
        self, actor: AuthenticatedUser, request: SystemSettingsUpdateRequest
    ) -> SystemSettingsResponse:
        sent_setting_names = request.model_fields_set
        missing_permission_keys = {
            PERMISSION_TO_CHANGE_SETTING[setting_name]
            for setting_name in sent_setting_names
            if not actor.has_permission(PERMISSION_TO_CHANGE_SETTING[setting_name])
        }
        if missing_permission_keys:
            raise PermissionDeniedError(
                "You do not have permission to do this. Missing: " + ", ".join(sorted(missing_permission_keys))
            )

        system_settings = await self.system_settings_repository.get_settings_for_update()
        if system_settings is None:
            raise NotFoundError("The system settings are missing. Run the database migrations again.")

        changes: dict[str, dict[str, int | str | None]] = {}
        for setting_name in sorted(sent_setting_names):
            old_value = getattr(system_settings, setting_name)
            new_value = getattr(request, setting_name)
            if old_value != new_value:
                changes[setting_name] = (
                    self._describe_secret_change(old_value, new_value)
                    if setting_name in SECRET_SETTING_NAMES
                    else {"old": old_value, "new": new_value}
                )
                setattr(system_settings, setting_name, new_value)

        if changes:
            system_settings.updated_by_user_id = actor.id
            system_settings = await self.system_settings_repository.save_settings(system_settings)
            await self.audit_log_service.record(
                actor, AuditAction.SYSTEM_SETTINGS_CHANGED, None, "system settings", changes
            )
        return self._to_response(system_settings)

    @staticmethod
    def _describe_secret_change(old_value: str | None, new_value: str | None) -> dict[str, str]:
        if new_value is None:
            return {"old": "set", "new": "removed"}
        return {"old": "set" if old_value else "not set", "new": "replaced" if old_value else "set"}

    @staticmethod
    def _to_response(system_settings: SystemSettings) -> SystemSettingsResponse:
        return SystemSettingsResponse(
            language_model_idle_unload_minutes=system_settings.language_model_idle_unload_minutes,
            has_hugging_face_token=system_settings.hugging_face_token is not None,
            updated_at=system_settings.updated_at,
        )

    async def _get_settings_row(self) -> SystemSettings:
        system_settings = await self.system_settings_repository.get_settings()
        if system_settings is None:
            raise NotFoundError("The system settings are missing. Run the database migrations again.")
        return system_settings
