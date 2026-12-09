import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

import { CHANGING_STATUSES, type InstanceStatus } from "../instance-types"

const STATUS_LABELS: Record<InstanceStatus, string> = {
  pending: "Queued",
  creating: "Creating",
  starting: "Starting",
  running: "Running",
  stopping: "Stopping",
  stopped: "Stopped",
  deleting: "Deleting",
  deleted: "Deleted",
  failed: "Failed",
}

const STATUS_COLORS: Partial<Record<InstanceStatus, string>> = {
  running: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  failed: "bg-destructive/10 text-destructive",
}

/** Green running, gray stopped, blue pulsing while changing, red failed. */
export function InstanceStatusBadge({ status }: { status: InstanceStatus }) {
  const isChanging = CHANGING_STATUSES.includes(status)
  return (
    <Badge
      variant="secondary"
      className={cn(STATUS_COLORS[status], isChanging && "bg-sky-500/15 text-sky-700 dark:text-sky-400")}
    >
      <span
        aria-hidden
        className={cn("size-1.5 rounded-full bg-current", isChanging && "animate-pulse")}
      />
      {STATUS_LABELS[status]}
    </Badge>
  )
}
