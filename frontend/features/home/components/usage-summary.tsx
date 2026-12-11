"use client"

import { UsageBar } from "@/components/shared/usage-bar"
import { Skeleton } from "@/components/ui/skeleton"
import { useMyInstanceUsage } from "@/features/instances/instance-hooks"

/** How much of my instance quota I use. Stopped instances count too, until they are deleted. */
export function UsageSummary() {
  const { usage } = useMyInstanceUsage()

  if (!usage) {
    return <Skeleton className="h-28 w-full" />
  }

  return (
    <div className="flex flex-col gap-3" title="Stopped instances count too, until they are deleted.">
      <UsageBar label="CPU cores" used={usage.used.cpu_cores} maximum={usage.maximum.cpu_cores} />
      <UsageBar
        label="Memory"
        used={usage.used.memory_in_gigabytes}
        maximum={usage.maximum.memory_in_gigabytes}
        unit="GB"
      />
      <UsageBar label="Disk" used={usage.used.disk_in_gigabytes} maximum={usage.maximum.disk_in_gigabytes} unit="GB" />
    </div>
  )
}
