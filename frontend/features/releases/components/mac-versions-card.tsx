"use client"

import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useNodes } from "@/features/nodes/node-hooks"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { CURRENT_RELEASE } from "../release-types"

/** Compared with the portal's version, so a Mac that missed an update stands out. */
function VersionBadge({ agentVersion }: { agentVersion: string | null }) {
  if (agentVersion === null) {
    return <Badge variant="secondary">Not reported yet</Badge>
  }
  if (!CURRENT_RELEASE) {
    return <Badge variant="secondary">{agentVersion}</Badge>
  }
  if (agentVersion === CURRENT_RELEASE.version) {
    return <Badge className="bg-running/12 text-running">{agentVersion}, up to date</Badge>
  }
  return <Badge className="bg-primary/12 text-primary">{agentVersion}, needs updating</Badge>
}

/** For admins: the version each Mac's node-agent runs. Hidden from people who cannot see the Macs. */
export function MacVersionsCard() {
  const canViewNodes = useHasPermission("nodes.view")
  const { data: nodes, isPending } = useNodes()

  if (!canViewNodes) {
    return null
  }
  const hasMacBehind = nodes?.some((node) => CURRENT_RELEASE && node.agent_version !== CURRENT_RELEASE.version)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Macs</CardTitle>
        <CardDescription>
          {hasMacBehind
            ? "A Mac that needs updating runs an older node-agent. On that Mac: cd ~/trinity && setup/update.sh"
            : "The version of Trinity each Mac's node-agent runs."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isPending ? (
          <Skeleton className="h-16 w-full" />
        ) : nodes && nodes.length > 0 ? (
          <ul className="flex flex-col divide-y">
            {nodes.map((node) => (
              <li key={node.id} className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
                <span className="truncate text-sm font-medium">{node.name}</span>
                <VersionBadge agentVersion={node.agent_version} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">No Macs have been added yet.</p>
        )}
      </CardContent>
    </Card>
  )
}
