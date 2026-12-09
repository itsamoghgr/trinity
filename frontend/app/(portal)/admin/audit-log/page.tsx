import type { Metadata } from "next"

import { AuditLogTable } from "@/features/audit-logs/components/audit-log-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Audit log" }

export default function AuditLogPage() {
  return (
    <RequirePermission permissionKey="audit_logs.view">
      <AuditLogTable />
    </RequirePermission>
  )
}
