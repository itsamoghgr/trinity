"""Builds the nodes repository and service for FastAPI dependency injection,
and reads the agent token a node-agent sends with its heartbeat."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import DatabaseSession
from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.service import AuditLogService
from app.modules.nodes.repository import NodeRepository
from app.modules.nodes.service import NodeService

agent_token_reader = HTTPBearer(auto_error=False, description="The node's agent token")


def get_node_repository(database_session: DatabaseSession) -> NodeRepository:
    return NodeRepository(database_session)


def get_node_service(
    node_repository: Annotated[NodeRepository, Depends(get_node_repository)],
    audit_log_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
) -> NodeService:
    return NodeService(node_repository, audit_log_service)


def get_agent_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(agent_token_reader)],
) -> str | None:
    return credentials.credentials if credentials else None
