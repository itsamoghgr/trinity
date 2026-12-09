"use client"

import { MonitorIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { useNodes } from "../node-hooks"
import { COLUMN_VISIBILITY, NodeRow } from "./node-row"
import { RegisterNodeDialog } from "./register-node-dialog"

/** The office Macs with their status and how much of each is given to instances. Refreshes by itself. */
export function NodeTable() {
  const { data: nodes, isPending, error } = useNodes()
  const canManageNodes = useHasPermission("nodes.manage")

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  const sortedNodes = [...nodes].sort((first, second) =>
    first.name.localeCompare(second.name)
  )
  const onlineCount = nodes.filter((node) => node.status === "online").length

  // The Add Mac button stays in the same place whether or not there are Macs yet. If it moved from
  // the empty state to the table header, adding the first Mac would remove the dialog that shows its token.
  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        <span className="mr-auto text-sm font-medium">
          {nodes.length} {nodes.length === 1 ? "Mac" : "Macs"}
          <span className="font-normal text-muted-foreground">
            {" "}
            · {onlineCount} online
          </span>
        </span>
        {canManageNodes ? <RegisterNodeDialog /> : null}
      </div>
      {nodes.length === 0 ? (
        <EmptyState
          icon={MonitorIcon}
          title="No Macs yet"
          description="Each Mac adds itself when setup-mac.sh node runs on it, with the join code under Add Mac. Instances are created on them."
        />
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">Name</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className={COLUMN_VISIBILITY.capacity}>CPU</TableHead>
              <TableHead className={COLUMN_VISIBILITY.capacity}>
                Memory
              </TableHead>
              <TableHead className={COLUMN_VISIBILITY.capacity}>Disk</TableHead>
              <TableHead className={COLUMN_VISIBILITY.heartbeat}>
                Last report
              </TableHead>
              <TableHead className="pr-4">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sortedNodes.map((node) => (
              <NodeRow key={node.id} node={node} />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  )
}
