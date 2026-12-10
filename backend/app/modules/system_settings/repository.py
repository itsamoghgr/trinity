"""Database queries for the system settings. Only SystemSettingsService uses this repository."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.system_settings.models import SystemSettings


class SystemSettingsRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    async def get_settings(self) -> SystemSettings | None:
        """None only if migration 0014's row was deleted by hand."""
        return await self.database_session.get(SystemSettings, 1)

    async def get_settings_for_update(self) -> SystemSettings | None:
        """Locks the row until the request ends, so two admins saving at once cannot mix up the audit log."""
        return await self.database_session.get(SystemSettings, 1, with_for_update=True)

    async def save_settings(self, system_settings: SystemSettings) -> SystemSettings:
        await self.database_session.flush()
        return system_settings
