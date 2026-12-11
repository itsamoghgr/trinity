"use client"

import Link from "next/link"
import { ArrowRightIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { ConnectInstanceDialog } from "@/features/instances/components/connect-instance-dialog"
import { useMyInstances } from "@/features/instances/instance-hooks"

/** Running instances with their ssh command, ready to copy. */
export function RunningInstances() {
  const { data: instances, isPending } = useMyInstances()

  if (isPending || !instances) {
    return <Skeleton className="h-40 w-full rounded-xl" />
  }
  const runningInstances = instances.filter((instance) => instance.status === "running")

  return (
    <Card>
      <CardHeader>
        <CardTitle>Running now</CardTitle>
        <CardDescription>
          {runningInstances.length === 0
            ? "None of your instances is running."
            : "Connect shows the ssh command, a short name for it, and how to copy files."}
        </CardDescription>
        <CardAction>
          <Button asChild variant="ghost" size="sm">
            <Link href="/instances">
              View all <ArrowRightIcon />
            </Link>
          </Button>
        </CardAction>
      </CardHeader>
      {runningInstances.length > 0 ? (
        <CardContent>
          <ul className="flex flex-col divide-y">
            {runningInstances.map((instance) => (
              <li key={instance.id} className="flex items-center gap-3 py-2 first:pt-0 last:pb-0">
                <div className="flex min-w-0 flex-1 flex-col">
                  <Link
                    href={`/instances/${instance.id}`}
                    className="font-mono text-sm font-medium break-all underline-offset-4 hover:underline"
                  >
                    {instance.name}
                  </Link>
                  <span className="text-xs text-muted-foreground tabular-nums">
                    {instance.cpu_cores} CPU · {instance.memory_in_gigabytes} GB
                    {instance.node_name ? ` · on ${instance.node_name}` : ""}
                  </span>
                </div>
                <ConnectInstanceDialog instance={instance} />
              </li>
            ))}
          </ul>
        </CardContent>
      ) : (
        <CardContent>
          <Button asChild size="sm" variant="outline">
            <Link href="/instances">{instances.length === 0 ? "Create an instance" : "Start one"}</Link>
          </Button>
        </CardContent>
      )}
    </Card>
  )
}
