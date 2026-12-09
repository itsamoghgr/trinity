import type { Metadata } from "next"

import { RequirePermission } from "@/features/profile/components/require-permission"
import { RoleTable } from "@/features/roles/components/role-table"

export const metadata: Metadata = { title: "Roles" }

export default function RolesPage() {
  return (
    <RequirePermission permissionKey="roles.manage">
      <RoleTable />
    </RequirePermission>
  )
}
