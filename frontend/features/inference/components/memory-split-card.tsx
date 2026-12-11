"use client"

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import { useMemorySplit } from "../inference-hooks"
import type { MacMemory } from "../inference-types"

/** The parts of a Mac's memory, in the order they fill the bar. The colours were checked for colour blindness. */
const MEMORY_PARTS = [
  { key: "kept_for_macos_in_gigabytes", label: "macOS", swatch: "bg-muted-foreground/45" },
  { key: "instances_in_gigabytes", label: "Instances", swatch: "bg-[#e5675e]" },
  { key: "language_models_in_gigabytes", label: "Models", swatch: "bg-[#9e241f] dark:bg-[#b52c25]" },
] as const

/** Each Mac's memory: kept for macOS, held by instances, held by loaded models, and free. Whoever asks first
 * gets the free memory, so this shows why a model can be "busy". */
export function MemorySplitCard() {
  const { data: macs, error } = useMemorySplit()

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>Memory on the Macs</CardTitle>
        <CardDescription>
          Instances and models share each Mac&rsquo;s memory, first come first served. A model that does not fit
          anywhere is busy until something is stopped or unloaded.
        </CardDescription>
      </CardHeader>
      {error ? (
        <p className="p-6 text-sm text-destructive">{error.message}</p>
      ) : !macs ? (
        <div className="p-6">
          <Skeleton className="h-16 w-full" />
        </div>
      ) : macs.length === 0 ? (
        <p className="p-6 text-sm text-muted-foreground">No Mac has reported in yet.</p>
      ) : (
        <div className="flex flex-col gap-5 px-6 py-5">
          <ul className="flex flex-col gap-4">
            {macs.map((mac) => (
              <MacMemoryBar key={mac.node_name} mac={mac} />
            ))}
          </ul>
          <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground" aria-label="Legend">
            {MEMORY_PARTS.map((part) => (
              <li key={part.key} className="flex items-center gap-1.5">
                <span className={cn("size-2.5 rounded-[3px]", part.swatch)} aria-hidden />
                {part.label}
              </li>
            ))}
            <li className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-[3px] border border-border bg-background" aria-hidden />
              Free
            </li>
          </ul>
        </div>
      )}
    </Card>
  )
}

function MacMemoryBar({ mac }: { mac: MacMemory }) {
  const total = Math.max(mac.total_in_gigabytes, 1)
  const summary = MEMORY_PARTS.map((part) => `${part.label} ${mac[part.key]} GB`).join(", ")
  return (
    <li className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-4 text-sm">
        <span className="font-medium">
          {mac.node_name}
          {!mac.is_online ? <span className="font-normal text-muted-foreground"> (offline)</span> : null}
          {!mac.runs_language_models ? <span className="font-normal text-muted-foreground"> (no models)</span> : null}
        </span>
        <span className="text-muted-foreground tabular-nums">
          <span className="font-medium text-foreground">{mac.free_in_gigabytes} GB</span> free of{" "}
          {mac.total_in_gigabytes} GB
        </span>
      </div>
      <div
        className={cn("flex h-3 gap-0.5 overflow-hidden rounded-full bg-muted", !mac.is_online && "opacity-50")}
        role="img"
        aria-label={`${mac.node_name}: ${summary}, ${mac.free_in_gigabytes} GB free of ${mac.total_in_gigabytes} GB`}
      >
        {MEMORY_PARTS.map((part) =>
          mac[part.key] > 0 ? (
            <div
              key={part.key}
              className={cn("h-full first:rounded-l-full", part.swatch)}
              style={{ width: `${(mac[part.key] / total) * 100}%` }}
              title={`${part.label}: ${mac[part.key]} GB`}
            />
          ) : null
        )}
      </div>
      <p className="text-xs text-muted-foreground tabular-nums">{summary}</p>
    </li>
  )
}
