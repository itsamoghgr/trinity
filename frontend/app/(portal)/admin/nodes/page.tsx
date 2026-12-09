import type { Metadata } from "next"

import { NodeTable } from "@/features/nodes/components/node-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Macs" }

export default function NodesPage() {
  return (
    <RequirePermission permissionKey="nodes.view">
      <NodeTable />
    </RequirePermission>
  )
}
