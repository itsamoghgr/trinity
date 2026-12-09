import type { Metadata } from "next"

import { AccessRequestTable } from "@/features/access-requests/components/access-request-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Access requests" }

export default function AccessRequestsPage() {
  return (
    <RequirePermission permissionKey="access_requests.review">
      <AccessRequestTable />
    </RequirePermission>
  )
}
