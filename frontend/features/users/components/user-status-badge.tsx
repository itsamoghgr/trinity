import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

import type { UserStatus } from "../user-types"

const STATUS_LABELS: Record<UserStatus, string> = {
  invited: "Invited",
  active: "Active",
  disabled: "Disabled",
}

const STATUS_COLORS: Record<UserStatus, string> = {
  invited: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  active: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  disabled: "bg-destructive/10 text-destructive",
}

/** Amber invited (has not set a password yet), green active, red disabled. */
export function UserStatusBadge({ status }: { status: UserStatus }) {
  return (
    <Badge variant="secondary" className={cn(STATUS_COLORS[status])}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {STATUS_LABELS[status]}
    </Badge>
  )
}
