"""HTTP endpoints for reading the audit log. Endpoints only call AuditLogService.

Recording happens inside other modules' services, never through HTTP.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.modules.audit_logs.dependencies import get_audit_log_service
from app.modules.audit_logs.schemas import AuditLogPage, AuditTargetType
from app.modules.audit_logs.service import AuditLogService
from app.modules.roles.schemas import PermissionKey
from app.modules.users.dependencies import require_permission
from app.modules.users.schemas import AuthenticatedUser

router = APIRouter(prefix="/api/audit-logs", tags=["audit_logs"])

AuditLogServiceDependency = Annotated[AuditLogService, Depends(get_audit_log_service)]
AuditLogViewer = Annotated[AuthenticatedUser, Depends(require_permission(PermissionKey.AUDIT_LOGS_VIEW))]


@router.get("", response_model=AuditLogPage)
async def list_entries(
    audit_log_viewer: AuditLogViewer,
    audit_log_service: AuditLogServiceDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: Annotated[uuid.UUID | None, Query(description="next_before from the previous page")] = None,
    target_type: AuditTargetType | None = None,
    target_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
):
    return await audit_log_service.list_entries(limit, before, target_type, target_id, actor_user_id)
