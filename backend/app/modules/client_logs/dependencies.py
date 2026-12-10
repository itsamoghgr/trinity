"""Builds the client logs repository and service for FastAPI dependency injection."""

from typing import Annotated

from fastapi import Depends

from app.modules.client_logs.repository import ClientLogRepository
from app.modules.client_logs.service import ClientLogService


def get_client_log_repository() -> ClientLogRepository:
    return ClientLogRepository()


def get_client_log_service(
    client_log_repository: Annotated[ClientLogRepository, Depends(get_client_log_repository)],
) -> ClientLogService:
    return ClientLogService(client_log_repository)
