import type { Metadata } from "next"

import { MacAccessRequestTable } from "@/features/mac-accounts/components/mac-access-request-table"
import { MacAccountTable } from "@/features/mac-accounts/components/mac-account-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Mac accounts" }

export default function MacAccountsPage() {
  return (
    <RequirePermission permissionKey="mac_accounts.manage">
      <div className="flex flex-col gap-6">
        <MacAccessRequestTable />
        <MacAccountTable />
      </div>
    </RequirePermission>
  )
}
