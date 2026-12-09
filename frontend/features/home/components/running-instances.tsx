"use client"

import Link from "next/link"
import { ArrowRightIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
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
            : "Copy a command into your terminal to connect."}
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
          <ul className="flex flex-col gap-2">
            {runningInstances.map((instance) => (
              <li key={instance.id} className="flex flex-col gap-1">
                <span className="font-mono text-sm font-medium">{instance.name}</span>
                {instance.ssh_command ? (
                  <div className="flex items-center gap-2 rounded-lg bg-muted/60 py-1 pr-1 pl-3">
                    <code className="min-w-0 flex-1 truncate font-mono text-xs" title={instance.ssh_command}>
                      {instance.ssh_command}
                    </code>
                    <CopyButton text={instance.ssh_command} label="ssh command" />
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        </CardContent>
      ) : null}
    </Card>
  )
}
