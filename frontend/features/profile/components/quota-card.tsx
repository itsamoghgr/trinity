"use client"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

import { useMyQuota } from "../profile-hooks"

/** The most this person may use across all their instances together. */
export function QuotaCard() {
  const { data: quota, isPending } = useMyQuota()

  if (isPending || !quota) {
    return <Skeleton className="h-48 w-full rounded-xl" />
  }

  const describeLimit = (maximum: number | null, unit = "") =>
    maximum === null ? "No limit" : `${maximum}${unit ? ` ${unit}` : ""}`
  const limits = [
    { label: "Instances", value: describeLimit(quota.effective.maximum_instances) },
    { label: "CPU cores", value: describeLimit(quota.effective.maximum_cpu_cores) },
    { label: "Memory", value: describeLimit(quota.effective.maximum_memory_in_gigabytes, "GB") },
    { label: "Disk", value: describeLimit(quota.effective.maximum_disk_in_gigabytes, "GB") },
  ]

  return (
    <Card>
      <CardHeader>
        <CardTitle>Your limits</CardTitle>
        <CardDescription>
          The most you can use across all your instances together. Ask an admin if you need more.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {limits.map((limit) => (
            <div key={limit.label} className="flex flex-col gap-1 rounded-lg bg-muted/50 p-3">
              <dt className="text-xs text-muted-foreground">{limit.label}</dt>
              <dd className="text-lg font-semibold tabular-nums">{limit.value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  )
}
