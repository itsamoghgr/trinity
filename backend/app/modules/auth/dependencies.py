"""Builds the auth repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.core.configuration import Settings, get_settings
from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import AuthService


def get_auth_repository(settings: Annotated[Settings, Depends(get_settings)]) -> AuthRepository:
    return AuthRepository(settings)


def get_auth_service(
    auth_repository: Annotated[AuthRepository, Depends(get_auth_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(auth_repository, settings)
