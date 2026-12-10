import type { Metadata } from "next"

import { NodeDetails } from "@/features/nodes/components/node-details"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Mac" }

export default async function NodePage({ params }: PageProps<"/admin/nodes/[nodeId]">) {
  const { nodeId } = await params
  return (
    <RequirePermission permissionKey="nodes.view">
      <NodeDetails nodeId={nodeId} />
    </RequirePermission>
  )
}
