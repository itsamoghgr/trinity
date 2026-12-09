import type { Metadata } from "next"

import { RequirePermission } from "@/features/profile/components/require-permission"
import { UserTable } from "@/features/users/components/user-table"

export const metadata: Metadata = { title: "Users" }

export default function UsersPage() {
  return (
    <RequirePermission permissionKey="users.view">
      <UserTable />
    </RequirePermission>
  )
}
