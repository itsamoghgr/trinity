"use client"

import Link from "next/link"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { ConnectInstanceDialog } from "@/features/instances/components/connect-instance-dialog"
import { useMyInstanceUsage, useMyInstances } from "@/features/instances/instance-hooks"

import { UsageSummary } from "./usage-summary"

const INSTANCES_SHOWN = 3

/** My instances: how many run, each running one with Connect for its ssh command, and my quota. */
export function RunningInstances() {
  const { data: instances, isPending } = useMyInstances()
  const { usage } = useMyInstanceUsage()

  if (isPending || !instances) {
    return <Skeleton className="h-56 w-full rounded-3xl" />
  }
  const runningInstances = instances.filter((instance) => instance.status === "running")
  const ownInstanceCount = usage?.used.instances ?? instances.filter((instance) => instance.status !== "deleted").length
  const maximumInstances = usage?.maximum.instances

  return (
    <section className="flex h-full flex-col gap-4 rounded-3xl bg-card p-5 glass-surface">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">Your instances</h2>
        <Link href="/instances" className="text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
          {ownInstanceCount}
          {maximumInstances !== undefined && maximumInstances !== null ? ` of ${maximumInstances}` : ""} made
        </Link>
      </div>
      <div className="flex items-baseline gap-2">
        <span className="text-4xl leading-none font-semibold tracking-[-0.04em] tabular-nums">
          {runningInstances.length}
        </span>
        <span className="text-sm text-muted-foreground">running</span>
      </div>

      {runningInstances.length > 0 ? (
        <ul className="flex flex-col divide-y">
          {runningInstances.slice(0, INSTANCES_SHOWN).map((instance) => (
            <li key={instance.id} className="flex items-center gap-3 py-1.5 first:pt-0 last:pb-0">
              <span aria-hidden className="size-2 shrink-0 animate-running-pulse rounded-full bg-running" />
              <div className="flex min-w-0 flex-1 flex-col">
                <Link
                  href={`/instances/${instance.id}`}
                  className="truncate font-mono text-sm font-medium underline-offset-4 hover:underline"
                >
                  {instance.name}
                </Link>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {instance.cpu_cores} CPU, {instance.memory_in_gigabytes} GB
                  {instance.node_name ? `, on ${instance.node_name}` : ""}
                </span>
              </div>
              <ConnectInstanceDialog instance={instance} />
            </li>
          ))}
        </ul>
      ) : (
        <Button asChild size="sm" variant="outline" className="self-start">
          <Link href="/instances">{ownInstanceCount === 0 ? "Create an instance" : "Start one"}</Link>
        </Button>
      )}

      <div className="mt-auto">
        <UsageSummary />
      </div>
    </section>
  )
}
