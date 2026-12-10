"use client"

import { useState } from "react"
import Link from "next/link"
import {
  EllipsisIcon,
  PencilIcon,
  PlayIcon,
  Trash2Icon,
  WrenchIcon,
} from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { TableCell, TableRow } from "@/components/ui/table"
import { useEveryonesInstances } from "@/features/instances/instance-hooks"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { useRemoveNode, useUpdateNode } from "../node-hooks"
import type { Node } from "../node-types"
import { EditNodeDialog } from "./edit-node-dialog"
import { NodeCapacity } from "./node-capacity"
import { NodeStatusBadge } from "./node-status-badge"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  capacity: "hidden md:table-cell",
  heartbeat: "hidden lg:table-cell",
}

const SECONDS_IN = { minute: 60, hour: 60 * 60, day: 24 * 60 * 60 }

/** The backend counts a Mac as gone after 3 missed heartbeats (30 seconds apart). */
const SECONDS_WITHOUT_HEARTBEAT_UNTIL_OFFLINE = 90

export function hasStoppedReporting(node: Node): boolean {
  return (
    node.last_heartbeat_at === null ||
    (Date.now() - new Date(node.last_heartbeat_at).getTime()) / 1000 > SECONDS_WITHOUT_HEARTBEAT_UNTIL_OFFLINE
  )
}

/** "12 seconds ago", "3 hours ago", or "Never" for a Mac that has not reported yet. */
export function describeHeartbeat(lastHeartbeatAt: string | null): string {
  if (lastHeartbeatAt === null) {
    return "Never"
  }
  const secondsAgo = Math.round(
    (Date.now() - new Date(lastHeartbeatAt).getTime()) / 1000
  )
  const format = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" })
  if (secondsAgo < SECONDS_IN.minute) {
    return format.format(-secondsAgo, "second")
  }
  if (secondsAgo < SECONDS_IN.hour) {
    return format.format(-Math.round(secondsAgo / SECONDS_IN.minute), "minute")
  }
  if (secondsAgo < SECONDS_IN.day) {
    return format.format(-Math.round(secondsAgo / SECONDS_IN.hour), "hour")
  }
  return format.format(-Math.round(secondsAgo / SECONDS_IN.day), "day")
}

type NodeActionsMenuProps = {
  node: Node
  /** Shown as a full button with a label (the Mac's own page) instead of an icon (the table). */
  isLabelled?: boolean
  /** After the Mac was removed, for example to leave its page. */
  onRemoved?: () => void
}

/** Edit, maintenance and remove, for people with nodes.manage. Used in the table and on the Mac's page. */
export function NodeActionsMenu({ node, isLabelled = false, onRemoved }: NodeActionsMenuProps) {
  const canManageNodes = useHasPermission("nodes.manage")
  const [isEditOpen, setIsEditOpen] = useState(false)
  const [isMaintenanceOpen, setIsMaintenanceOpen] = useState(false)
  const [isRemoveOpen, setIsRemoveOpen] = useState(false)
  const updateNode = useUpdateNode()
  const removeNode = useRemoveNode()

  const isInMaintenance = node.status === "maintenance"
  const hasInstances =
    node.allocated_cpu_cores + node.allocated_memory_in_gigabytes + node.allocated_disk_in_gigabytes > 0
  // A Mac that is gone for good can only be removed together with its instances.
  const removesInstances = hasInstances && hasStoppedReporting(node)
  // Their names, for the confirmation; only people who may see everyone's instances get them.
  const everyonesInstances = useEveryonesInstances(isRemoveOpen && removesInstances)
  const instanceNames = (everyonesInstances.data ?? [])
    .filter((instance) => instance.node_name === node.name && instance.status !== "deleted")
    .map((instance) => instance.name)

  let removeDescription =
    "Its node-agent is refused from then on. To use this Mac again, add it again and run setup-mac.sh node."
  if (removesInstances) {
    const instanceList = instanceNames.length > 0 ? ` (${instanceNames.join(", ")})` : ""
    removeDescription =
      (node.last_heartbeat_at === null
        ? "It never reported. "
        : `It stopped reporting ${describeHeartbeat(node.last_heartbeat_at)}. `) +
      `Its instances${instanceList} are marked deleted: their owners lose them and get their quota back. ` +
      "If the Mac ever comes back, their VMs are still on its disk and must be deleted there by hand. " +
      removeDescription
  } else if (hasInstances) {
    removeDescription =
      "It still has instances and still reports, so it cannot be removed yet. Delete its instances first; " +
      "to stop new ones landing on it meanwhile, put it in maintenance."
  }

  function remove() {
    removeNode.mutate(
      { nodeId: node.id, removeInstances: removesInstances },
      {
        onSuccess: () => {
          toast.success(
            removesInstances
              ? `${node.name} and its instances were removed from Trinity.`
              : `${node.name} was removed from Trinity.`
          )
          onRemoved?.()
        },
        onError: (error) => toast.error(error.message),
      }
    )
  }

  function setMaintenance(shouldBeInMaintenance: boolean) {
    updateNode.mutate(
      {
        nodeId: node.id,
        changes: { status: shouldBeInMaintenance ? "maintenance" : "online" },
      },
      {
        onSuccess: () =>
          toast.success(
            shouldBeInMaintenance
              ? `${node.name} is in maintenance. No new instances are placed on it.`
              : `${node.name} takes new instances again.`
          ),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  if (!canManageNodes) {
    return null
  }
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          {isLabelled ? (
            <Button variant="outline">
              <EllipsisIcon /> Manage
            </Button>
          ) : (
            <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${node.name}`}>
              <EllipsisIcon />
            </Button>
          )}
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onClick={() => setIsEditOpen(true)}>
            <PencilIcon /> Edit
          </DropdownMenuItem>
          {isInMaintenance ? (
            <DropdownMenuItem
              disabled={updateNode.isPending}
              onClick={() => setMaintenance(false)}
            >
              <PlayIcon /> End maintenance
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem
              disabled={updateNode.isPending}
              onClick={() => setIsMaintenanceOpen(true)}
            >
              <WrenchIcon /> Start maintenance
            </DropdownMenuItem>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem
            variant="destructive"
            disabled={removeNode.isPending}
            onClick={() => setIsRemoveOpen(true)}
          >
            <Trash2Icon /> Remove
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <EditNodeDialog
        node={node}
        open={isEditOpen}
        onOpenChange={setIsEditOpen}
      />
      <ConfirmDialog
        open={isMaintenanceOpen}
        onOpenChange={setIsMaintenanceOpen}
        title={`Put ${node.name} in maintenance?`}
        description="No new instances are placed on this Mac. Instances already on it keep running."
        confirmLabel="Start maintenance"
        onConfirm={() => setMaintenance(true)}
      />
      <ConfirmDialog
        open={isRemoveOpen}
        onOpenChange={setIsRemoveOpen}
        title={
          removesInstances
            ? `Remove ${node.name} and its instances?`
            : `Remove ${node.name} from Trinity?`
        }
        description={removeDescription}
        confirmLabel={removesInstances ? "Remove Mac and instances" : "Remove Mac"}
        onConfirm={remove}
        isDestructive
      />
    </>
  )
}

export function NodeRow({ node }: { node: Node }) {
  return (
    <TableRow>
      <TableCell className="pl-4">
        <Link
          href={`/admin/nodes/${node.id}`}
          className="font-mono font-medium underline-offset-4 hover:underline focus-visible:underline"
        >
          {node.name}
        </Link>
        <span className="block text-xs text-muted-foreground">
          {node.public_address} ·{" "}
          {node.instance_network === "bridged"
            ? "instances on the network"
            : "instances private (only reachable on this Mac)"}
          {node.runs_language_models ? " · runs language models" : ""}
        </span>
      </TableCell>
      <TableCell>
        <NodeStatusBadge status={node.status} />
      </TableCell>
      {/* Until its first report the Mac's size is unknown, so there is nothing to measure against yet. */}
      {node.last_heartbeat_at === null ? (
        <TableCell
          colSpan={3}
          className={`${COLUMN_VISIBILITY.capacity} text-xs text-muted-foreground`}
        >
          Waiting for its first report. Run{" "}
          <code className="font-mono">bash setup/setup-mac.sh node</code> on
          this Mac with its id and token.
        </TableCell>
      ) : (
        <>
          <TableCell className={COLUMN_VISIBILITY.capacity}>
            <NodeCapacity
              label="CPU cores"
              allocated={node.allocated_cpu_cores}
              usable={node.total_cpu_cores - node.reserved_cpu_cores}
            />
          </TableCell>
          <TableCell className={COLUMN_VISIBILITY.capacity}>
            <NodeCapacity
              label="Memory"
              allocated={node.allocated_memory_in_gigabytes}
              usable={
                node.total_memory_in_gigabytes -
                node.reserved_memory_in_gigabytes
              }
              unit="GB"
            />
          </TableCell>
          <TableCell className={COLUMN_VISIBILITY.capacity}>
            <NodeCapacity
              label="Disk"
              allocated={node.allocated_disk_in_gigabytes}
              usable={
                node.total_disk_in_gigabytes - node.reserved_disk_in_gigabytes
              }
              unit="GB"
            />
          </TableCell>
        </>
      )}
      <TableCell
        className={`${COLUMN_VISIBILITY.heartbeat} text-muted-foreground`}
      >
        {describeHeartbeat(node.last_heartbeat_at)}
        {node.agent_version ? (
          <span className="block text-xs">Agent {node.agent_version}</span>
        ) : null}
      </TableCell>
      <TableCell className="w-10 pr-4 text-right">
        <NodeActionsMenu node={node} />
      </TableCell>
    </TableRow>
  )
}
