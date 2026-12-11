"use client"

import { useEffect, useState } from "react"
import Link from "next/link"

import { Skeleton } from "@/components/ui/skeleton"
import { useLanguageModelLoads, useMemorySplit } from "@/features/inference/inference-hooks"
import type { LanguageModelLoad, MacMemory } from "@/features/inference/inference-types"
import { useNodes } from "@/features/nodes/node-hooks"
import type { Node } from "@/features/nodes/node-types"
import { useHasAnyPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

/** The parts of a Mac's memory, in the order they fill the bar (same colours as the Models page). */
const MEMORY_PARTS = [
  { key: "kept_for_macos_in_gigabytes", label: "macOS", swatch: "bg-muted-foreground/45" },
  { key: "instances_in_gigabytes", label: "Instances", swatch: "bg-[#e5675e]" },
  { key: "language_models_in_gigabytes", label: "Models", swatch: "bg-[#9e241f] dark:bg-[#b52c25]" },
] as const

/** A part is labelled inside the bar only when it is at least this share of the Mac's memory. */
const SMALLEST_LABELLED_SHARE = 0.12

/** "just now", "12 s ago", "3 min ago", counting up every second. */
function useTimeSince(timestamp: number): string {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  if (timestamp === 0) {
    return ""
  }
  const seconds = Math.max(0, Math.round((now - timestamp) / 1000))
  if (seconds < 3) {
    return "just now"
  }
  return seconds < 60 ? `${seconds} s ago` : `${Math.floor(seconds / 60)} min ago`
}

/** "mlx-community/Qwen3-4B-4bit" → "Qwen3-4B-4bit" */
function shortNameOf(huggingFaceRepository: string): string {
  return huggingFaceRepository.split("/").at(-1) ?? huggingFaceRepository
}

/** Only for people who may use, add or manage the models: the data behind it is theirs to see. */
export function MacsLivePanel() {
  const canSeeModels = useHasAnyPermission(["language_models.use", "language_models.add", "language_models.manage"])
  return canSeeModels ? <MacsLivePanelContent /> : null
}

/** The office Macs right now: how each one's memory is split between macOS, instances and models, and what is
 * free. Followed every 30 seconds; the bars move when something starts, stops, loads or unloads. */
function MacsLivePanelContent() {
  const { data: macs, error, dataUpdatedAt } = useMemorySplit()
  const { data: loads } = useLanguageModelLoads()
  // Only for people who may see the Macs (nodes.view): adds cores and how exo is doing.
  const { data: nodes } = useNodes()
  const updated = useTimeSince(dataUpdatedAt)

  if (error) {
    return <p className="rounded-3xl bg-card p-6 text-sm text-destructive glass-surface">{error.message}</p>
  }
  if (!macs) {
    return <Skeleton className="h-72 w-full rounded-3xl" />
  }

  const onlineMacs = macs.filter((mac) => mac.is_online)
  const freeMemory = onlineMacs.reduce((total, mac) => total + mac.free_in_gigabytes, 0)
  const totalMemory = onlineMacs.reduce((total, mac) => total + mac.total_in_gigabytes, 0)
  const nodesByName = new Map((nodes ?? []).map((node) => [node.name, node]))
  const onlineNodes = (nodes ?? []).filter((node) => node.status === "online")
  const readyLoads = (loads ?? []).filter((load) => load.state === "ready")

  return (
    <section
      aria-labelledby="macs-live-title"
      className="relative flex flex-col gap-6 overflow-hidden rounded-3xl bg-card p-5 glass-surface sm:p-7"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <h2 id="macs-live-title" className="text-lg font-semibold tracking-[-0.01em]">
          The Macs
        </h2>
        <p className="flex items-center gap-2 text-xs text-muted-foreground tabular-nums" aria-live="off">
          <span aria-hidden className="size-2 animate-running-pulse rounded-full bg-running" />
          Live, updated {updated}
        </p>
      </div>

      {macs.length === 0 ? (
        <p className="text-sm text-muted-foreground">No Mac has reported in yet.</p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-x-8 gap-y-5 sm:grid-cols-4">
            <BigNumber label="Free memory" value={`${freeMemory}`} unit="GB" detail={`of ${totalMemory} GB online`} />
            <BigNumber
              label="Macs online"
              value={`${onlineMacs.length}`}
              unit={`of ${macs.length}`}
              detail={onlineMacs.length === macs.length ? "all reporting" : `${macs.length - onlineMacs.length} not reporting`}
            />
            {nodes ? (
              <BigNumber
                label="Free CPU cores"
                value={`${onlineNodes.reduce((total, node) => total + node.free_cpu_cores, 0)}`}
                unit={`of ${onlineNodes.reduce((total, node) => total + node.total_cpu_cores, 0)}`}
                detail="for new instances"
              />
            ) : null}
            <BigNumber
              label="Models in memory"
              value={`${readyLoads.length}`}
              unit={loads && loads.length > readyLoads.length ? `+${loads.length - readyLoads.length} loading` : ""}
              detail={readyLoads.length === 0 ? "one loads on its first message" : "answering now"}
            />
          </dl>

          <ul className="flex flex-col gap-5">
            {macs.map((mac) => (
              <MacRow key={mac.node_name} mac={mac} node={nodesByName.get(mac.node_name)} loads={loads ?? []} />
            ))}
          </ul>

          <div className="flex flex-wrap items-center justify-between gap-3">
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
            {nodes ? (
              <Link href="/admin/nodes" className="text-xs font-medium text-primary underline-offset-4 hover:underline">
                Manage the Macs
              </Link>
            ) : null}
          </div>
        </>
      )}
    </section>
  )
}

function BigNumber({ label, value, unit, detail }: { label: string; value: string; unit: string; detail: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="flex items-baseline gap-1.5">
        <span className="text-4xl leading-none font-semibold tracking-[-0.04em] tabular-nums">{value}</span>
        {unit ? <span className="text-sm text-muted-foreground tabular-nums">{unit}</span> : null}
      </dd>
      <dd className="truncate text-xs text-muted-foreground">{detail}</dd>
    </div>
  )
}

/** What exo is doing on a Mac, when the person may see it; else only whether the Mac runs models. */
function describeModels(mac: MacMemory, node: Node | undefined): string {
  if (!mac.runs_language_models) {
    return "no models"
  }
  const state = node?.inference_engine.state
  if (state === "running") {
    return "exo running"
  }
  if (state === "starting") {
    return "exo starting"
  }
  if (state === "failed") {
    return "exo failed"
  }
  if (state === "off" || state === "not_installed") {
    return "exo off"
  }
  return "runs models"
}

function MacRow({ mac, node, loads }: { mac: MacMemory; node: Node | undefined; loads: LanguageModelLoad[] }) {
  const total = Math.max(mac.total_in_gigabytes, 1)
  const modelsHere = loads
    .filter((load) => load.shares.some((share) => share.node_name === mac.node_name))
    .map((load) => shortNameOf(load.hugging_face_repository))
  const summary = MEMORY_PARTS.map((part) => `${part.label} ${mac[part.key]} GB`).join(", ")
  const modelsState = describeModels(mac, node)

  return (
    <li className={cn("flex flex-col gap-2", !mac.is_online && "opacity-55")}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 items-center gap-2.5">
          <span
            aria-hidden
            className={cn("size-2 shrink-0 rounded-full", mac.is_online ? "bg-running" : "bg-muted-foreground/50")}
          />
          <span className="truncate font-medium">{mac.node_name}</span>
          <span className="text-xs text-muted-foreground">{mac.is_online ? "online" : "offline"}</span>
          <span
            className={cn(
              "rounded-full border px-2 py-0.5 text-[11px] text-muted-foreground",
              modelsState === "exo failed" && "border-destructive/40 text-destructive"
            )}
          >
            {modelsState}
          </span>
          {node ? (
            <span className="hidden text-xs text-muted-foreground tabular-nums sm:inline">
              {node.free_cpu_cores} of {node.total_cpu_cores} cores free
            </span>
          ) : null}
        </div>
        <span className="text-sm text-muted-foreground tabular-nums">
          <span className="font-semibold text-foreground">{mac.free_in_gigabytes} GB</span> free of{" "}
          {mac.total_in_gigabytes} GB
        </span>
      </div>
      <div
        className="flex h-7 gap-0.5 overflow-hidden rounded-xl bg-muted/70"
        role="img"
        aria-label={`${mac.node_name}: ${summary}, ${mac.free_in_gigabytes} GB free of ${mac.total_in_gigabytes} GB`}
      >
        {MEMORY_PARTS.map((part) => {
          const gigabytes = mac[part.key]
          if (gigabytes <= 0) {
            return null
          }
          const share = gigabytes / total
          const title =
            part.key === "language_models_in_gigabytes" && modelsHere.length > 0
              ? `${part.label}: ${gigabytes} GB (${modelsHere.join(", ")})`
              : `${part.label}: ${gigabytes} GB`
          return (
            <div
              key={part.key}
              className={cn(
                "flex h-full items-center overflow-hidden px-2 text-[11px] font-medium whitespace-nowrap text-white transition-[width] duration-700 ease-out motion-reduce:transition-none",
                part.swatch
              )}
              style={{ width: `${share * 100}%` }}
              title={title}
            >
              {share >= SMALLEST_LABELLED_SHARE ? `${part.label} ${gigabytes} GB` : null}
            </div>
          )
        })}
      </div>
      {modelsHere.length > 0 ? (
        <p className="truncate text-xs text-muted-foreground">In memory here: {modelsHere.join(", ")}</p>
      ) : null}
    </li>
  )
}
