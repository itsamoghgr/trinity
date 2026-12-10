"""Request and response shapes for the settings admins change for all of Trinity."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

ONE_YEAR_IN_MINUTES = 365 * 24 * 60

IdleUnloadMinutes = Annotated[int, Field(gt=0, le=ONE_YEAR_IN_MINUTES)]


class SystemSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # How long a model may go without requests before Trinity unloads it; null: never.
    language_model_idle_unload_minutes: int | None
    updated_at: datetime


class SystemSettingsUpdateRequest(BaseModel):
    """Only the settings that are sent are changed. Send language_model_idle_unload_minutes: null for "never"."""

    language_model_idle_unload_minutes: IdleUnloadMinutes | None = None
