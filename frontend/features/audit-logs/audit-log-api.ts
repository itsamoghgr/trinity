import { callBackend } from "@/lib/api-client"

import type { AuditLogFilters, AuditLogPage } from "./audit-log-types"

const PAGE_SIZE = 50

export function fetchAuditLogPage(filters: AuditLogFilters, before: string | null): Promise<AuditLogPage> {
  const query = new URLSearchParams({ limit: String(PAGE_SIZE) })
  if (before) {
    query.set("before", before)
  }
  if (filters.targetType) {
    query.set("target_type", filters.targetType)
  }
  if (filters.actorUserId) {
    query.set("actor_user_id", filters.actorUserId)
  }
  return callBackend<AuditLogPage>(`/api/audit-logs?${query}`)
}
