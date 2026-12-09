"use client"

import { UsageBar } from "@/components/shared/usage-bar"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useMyInstanceUsage } from "@/features/instances/instance-hooks"

export function UsageSummary() {
  const { usage } = useMyInstanceUsage()

  if (!usage) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Your usage</CardTitle>
        <CardDescription>Stopped instances count too, until they are deleted.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <UsageBar label="Instances" used={usage.used.instances} maximum={usage.maximum.instances} />
        <UsageBar label="CPU cores" used={usage.used.cpu_cores} maximum={usage.maximum.cpu_cores} />
        <UsageBar
          label="Memory"
          used={usage.used.memory_in_gigabytes}
          maximum={usage.maximum.memory_in_gigabytes}
          unit="GB"
        />
        <UsageBar label="Disk" used={usage.used.disk_in_gigabytes} maximum={usage.maximum.disk_in_gigabytes} unit="GB" />
      </CardContent>
    </Card>
  )
}
