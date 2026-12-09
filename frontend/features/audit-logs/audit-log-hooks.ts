"use client"

import { useInfiniteQuery } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import { fetchAuditLogPage } from "./audit-log-api"
import type { AuditLogFilters } from "./audit-log-types"

/** The audit log, newest first, one page at a time. Only loads for people with audit_logs.view. */
export function useAuditLog(filters: AuditLogFilters) {
  const session = useSession()
  const canViewAuditLog = useHasPermission("audit_logs.view")
  return useInfiniteQuery({
    queryKey: ["audit-logs", filters],
    queryFn: ({ pageParam }) => fetchAuditLogPage(filters, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_before,
    enabled: session.status === "signed-in" && canViewAuditLog,
  })
}
