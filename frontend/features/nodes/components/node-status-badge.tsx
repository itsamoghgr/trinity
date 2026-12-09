import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

import type { NodeStatus } from "../node-types"

const STATUS_LABELS: Record<NodeStatus, string> = {
  online: "Online",
  offline: "Offline",
  maintenance: "Maintenance",
}

const STATUS_COLORS: Record<NodeStatus, string> = {
  online: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  offline: "bg-destructive/10 text-destructive",
  maintenance: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
}

/** Green online, red offline (no heartbeat lately), amber maintenance (no new instances placed here). */
export function NodeStatusBadge({ status }: { status: NodeStatus }) {
  return (
    <Badge variant="secondary" className={cn(STATUS_COLORS[status])}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {STATUS_LABELS[status]}
    </Badge>
  )
}
