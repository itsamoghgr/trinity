"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { ArrowLeftIcon, SearchXIcon, ServerIcon } from "lucide-react"

import { CopyButton } from "@/components/shared/copy-button"
import { EmptyState } from "@/components/shared/empty-state"
import { UsageBar } from "@/components/shared/usage-bar"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useEveryonesInstances } from "@/features/instances/instance-hooks"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { isNodeNotFound, useNode } from "../node-hooks"
import type { Node } from "../node-types"
import { NodeLanguageModelsCard } from "./node-language-models-card"
import { NodeModelsCard } from "./node-models-card"
import { describeHeartbeat, NodeActionsMenu } from "./node-row"
import { NodeStatusBadge } from "./node-status-badge"

function formatDateTime(timestamp: string | null): string {
  return timestamp === null
    ? "—"
    : new Date(timestamp).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
}

/**
 * Everything about one Mac on its own page: language models (switch, exo's state, restart), how much of
 * it instances use, its details, and the instances on it. Refreshes by itself.
 */
export function NodeDetails({ nodeId }: { nodeId: string }) {
  const { data: node, isPending, error } = useNode(nodeId)

  if (isPending) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-16 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    )
  }
  if (isNodeNotFound(error)) {
    return (
      <EmptyState
        icon={SearchXIcon}
        title="Mac not found"
        description="It was removed from Trinity, or the link is wrong."
        action={
          <Button asChild variant="outline">
            <Link href="/admin/nodes">
              <ArrowLeftIcon /> All Macs
            </Link>
          </Button>
        }
      />
    )
  }
  if (error || !node) {
    return <p className="text-sm text-destructive">{error?.message ?? "Could not load the Mac."}</p>
  }

  return (
    <>
      <NodeHeader node={node} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-6">
          <NodeLanguageModelsCard node={node} />
          <NodeModelsCard node={node} />
          <CapacityCard node={node} />
          <InstancesCard node={node} />
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <AboutCard node={node} />
        </div>
      </div>
    </>
  )
}

function NodeHeader({ node }: { node: Node }) {
  const router = useRouter()
  const hasReported = node.last_heartbeat_at !== null
  return (
    <div className="flex flex-wrap items-start gap-4">
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-mono text-[34px] leading-tight font-bold tracking-[-0.025em] break-all">{node.name}</h1>
          <NodeStatusBadge status={node.status} />
        </div>
        <p className="text-sm text-muted-foreground">
          {hasReported
            ? `${node.total_cpu_cores} CPU cores, ${node.total_memory_in_gigabytes} GB memory, ` +
              `${node.total_disk_in_gigabytes} GB disk. Last report ${describeHeartbeat(node.last_heartbeat_at)}.`
            : "Waiting for its first report. Run setup/setup-mac.sh node on this Mac."}
        </p>
      </div>
      <NodeActionsMenu node={node} isLabelled onRemoved={() => router.push("/admin/nodes")} />
    </div>
  )
}

/** How much of the Mac instances (and, for memory, language models) use, out of what is not kept for macOS. */
function CapacityCard({ node }: { node: Node }) {
  const modelMemory = node.language_model_memory_in_gigabytes
  return (
    <Card>
      <CardHeader>
        <CardTitle>{modelMemory > 0 ? "Given to instances and models" : "Given to instances"}</CardTitle>
        <CardDescription>
          Kept free for macOS: {node.reserved_cpu_cores} CPU cores, {node.reserved_memory_in_gigabytes} GB memory,{" "}
          {node.reserved_disk_in_gigabytes} GB disk. Change it with Manage › Edit.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {node.last_heartbeat_at === null ? (
          <p className="text-sm text-muted-foreground">Its size is known after its first report.</p>
        ) : (
          <>
            <UsageBar
              label="CPU cores"
              used={node.allocated_cpu_cores}
              maximum={node.total_cpu_cores - node.reserved_cpu_cores}
            />
            <div className="flex flex-col gap-1.5">
              <UsageBar
                label="Memory"
                used={node.allocated_memory_in_gigabytes + modelMemory}
                maximum={node.total_memory_in_gigabytes - node.reserved_memory_in_gigabytes}
                unit="GB"
              />
              {modelMemory > 0 ? (
                <p className="text-xs text-muted-foreground">
                  {node.allocated_memory_in_gigabytes} GB for instances and {modelMemory} GB for loaded language
                  models. Whichever asks first gets the memory.
                </p>
              ) : null}
            </div>
            <UsageBar
              label="Disk"
              used={node.allocated_disk_in_gigabytes}
              maximum={node.total_disk_in_gigabytes - node.reserved_disk_in_gigabytes}
              unit="GB"
            />
          </>
        )}
      </CardContent>
    </Card>
  )
}

/** The instances on this Mac. Only for people who may see everyone's instances. */
function InstancesCard({ node }: { node: Node }) {
  const canViewAllInstances = useHasPermission("instances.view_all")
  const everyonesInstances = useEveryonesInstances(canViewAllInstances)

  if (!canViewAllInstances) {
    return null
  }
  const instances = (everyonesInstances.data ?? [])
    .filter((instance) => instance.node_name === node.name && instance.status !== "deleted")
    .sort((first, second) => first.name.localeCompare(second.name))

  return (
    <Card>
      <CardHeader>
        <CardTitle>Instances</CardTitle>
        <CardDescription>
          {instances.length === 0
            ? "No instances on this Mac."
            : `${instances.length} ${instances.length === 1 ? "instance" : "instances"} on this Mac.`}
        </CardDescription>
      </CardHeader>
      {everyonesInstances.isPending ? (
        <CardContent>
          <Skeleton className="h-16 w-full" />
        </CardContent>
      ) : instances.length > 0 ? (
        <CardContent>
          <ul className="flex flex-col divide-y rounded-lg border">
            {instances.map((instance) => (
              <li key={instance.id}>
                <Link
                  href={`/instances/${instance.id}`}
                  className="flex items-center gap-3 px-3 py-2.5 transition-colors hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none"
                >
                  <ServerIcon className="size-4 shrink-0 text-muted-foreground" />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate text-sm font-medium">{instance.name}</span>
                    <span className="truncate text-xs text-muted-foreground">
                      {instance.owner_full_name}, {instance.cpu_cores} CPU, {instance.memory_in_gigabytes} GB
                    </span>
                  </span>
                  <span className="text-xs text-muted-foreground capitalize">{instance.status}</span>
                </Link>
              </li>
            ))}
          </ul>
        </CardContent>
      ) : null}
    </Card>
  )
}

type DetailProps = {
  label: string
  value: string
  canCopy?: boolean
  isCode?: boolean
}

function Detail({ label, value, canCopy = false, isCode = false }: DetailProps) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 first:pt-0 last:pb-0">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="flex min-w-0 items-center gap-1 text-right text-sm">
        <span className={isCode ? "font-mono break-all" : "break-words"}>{value}</span>
        {canCopy && value !== "—" ? <CopyButton text={value} label={label} /> : null}
      </dd>
    </div>
  )
}

function AboutCard({ node }: { node: Node }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Details</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col divide-y">
          <Detail label="Address" value={node.public_address} canCopy isCode />
          <Detail label="Node-agent" value={node.agent_url} isCode />
          <Detail
            label="Instances"
            value={node.instance_network === "bridged" ? "On the office network" : "Private, on this Mac"}
          />
          <Detail label="Agent version" value={node.agent_version ?? "—"} />
          <Detail label="exo version" value={node.inference_engine.version ?? "—"} />
          <Detail label="Last report" value={formatDateTime(node.last_heartbeat_at)} />
          <Detail label="Added" value={formatDateTime(node.created_at)} />
          <Detail label="Mac id" value={node.id} canCopy isCode />
        </dl>
      </CardContent>
    </Card>
  )
}
