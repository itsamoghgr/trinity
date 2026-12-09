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
  running: "bg-running/12 text-running",
  failed: "bg-destructive/10 text-destructive",
}

/** Green with a pulse while running, gray stopped, Trinity red while changing, red failed. */
export function InstanceStatusBadge({ status }: { status: InstanceStatus }) {
  const isChanging = CHANGING_STATUSES.includes(status)
  return (
    <Badge
      variant="secondary"
      className={cn(STATUS_COLORS[status], isChanging && "bg-primary/12 text-primary")}
    >
      <span
        aria-hidden
        className={cn("size-1.5 rounded-full bg-current", status === "running" && "animate-running-pulse", isChanging && "animate-pulse")}
      />
      {STATUS_LABELS[status]}
    </Badge>
  )
}
