"""Request and response shapes for the settings admins change for all of Trinity."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

ONE_YEAR_IN_MINUTES = 365 * 24 * 60

IdleUnloadMinutes = Annotated[int, Field(gt=0, le=ONE_YEAR_IN_MINUTES)]
# A Hugging Face access token, for example hf_AbCd…: one word, no spaces.
HuggingFaceToken = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=8, max_length=200, pattern=r"^\S+$")
]


class SystemSettingsResponse(BaseModel):
    # How long a model may go without requests before Trinity unloads it; null: never.
    language_model_idle_unload_minutes: int | None
    # Only whether there is one: the token itself is never shown again after it is saved.
    has_hugging_face_token: bool
    updated_at: datetime


class SystemSettingsUpdateRequest(BaseModel):
    """Only the settings that are sent are changed. Send language_model_idle_unload_minutes: null for "never",
    and hugging_face_token: null to remove the token."""

    language_model_idle_unload_minutes: IdleUnloadMinutes | None = None
    hugging_face_token: HuggingFaceToken | None = None
