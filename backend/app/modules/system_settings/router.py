"""HTTP endpoints for the settings admins change for all of Trinity.

Anyone logged in may read them; changing one needs that setting's permission, which the service checks.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.modules.system_settings.dependencies import get_system_settings_service
from app.modules.system_settings.schemas import SystemSettingsResponse, SystemSettingsUpdateRequest
from app.modules.system_settings.service import SystemSettingsService
from app.modules.users.dependencies import CurrentUser, get_current_user

router = APIRouter(prefix="/api/system-settings", tags=["system_settings"])

SystemSettingsServiceDependency = Annotated[SystemSettingsService, Depends(get_system_settings_service)]


@router.get("", response_model=SystemSettingsResponse, dependencies=[Depends(get_current_user)])
async def get_settings(system_settings_service: SystemSettingsServiceDependency):
    return await system_settings_service.get_settings()


@router.patch("", response_model=SystemSettingsResponse)
async def update_settings(
    request: SystemSettingsUpdateRequest,
    current_user: CurrentUser,
    system_settings_service: SystemSettingsServiceDependency,
):
    return await system_settings_service.update_settings(current_user, request)
