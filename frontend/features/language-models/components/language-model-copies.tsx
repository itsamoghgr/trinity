"use client"

import { CheckIcon, CircleAlertIcon } from "lucide-react"

import { copyPercentage, describeCopiedBytes, describeCopy } from "../language-model-hooks"
import type { LanguageModelCopy } from "../language-model-types"
import { LanguageModelProgress } from "./language-model-progress"

/** Where a model is on each Mac's disk: a tick once it is there, a live bar while it is coming, and the
 * problem when it failed. detailed adds how many GB came so far (the model's own page). */
export function LanguageModelCopies({ copies, detailed = false }: { copies: LanguageModelCopy[]; detailed?: boolean }) {
  if (copies.length === 0) {
    return <span className="text-sm text-muted-foreground">No Mac runs language models</span>
  }
  return (
    <ul className="flex min-w-0 flex-col gap-2.5">
      {copies.map((copy) => (
        <li key={copy.node_id} className="min-w-0">
          <CopyOnMac copy={copy} detailed={detailed} />
        </li>
      ))}
    </ul>
  )
}

function CopyOnMac({ copy, detailed }: { copy: LanguageModelCopy; detailed: boolean }) {
  if (copy.state === "ready") {
    return (
      <span className="flex items-center gap-2 text-sm">
        <CheckIcon className="size-3.5 shrink-0 text-running" aria-hidden />
        <span className="truncate font-medium">{copy.node_name}</span>
        <span className="text-muted-foreground">On disk</span>
      </span>
    )
  }
  if (copy.state === "failed") {
    return (
      <div className="flex min-w-0 flex-col gap-0.5 text-sm">
        <span className="flex items-center gap-2">
          <CircleAlertIcon className="size-3.5 shrink-0 text-destructive" aria-hidden />
          <span className="truncate font-medium">{copy.node_name}</span>
          <span className="text-destructive">Failed</span>
        </span>
        {copy.problem ? (
          <span className={detailed ? "pl-5.5 text-xs text-destructive" : "line-clamp-2 pl-5.5 text-xs text-destructive"} title={copy.problem}>
            {copy.problem}
          </span>
        ) : null}
      </div>
    )
  }

  // Waiting: the Mac picks the model up within seconds, or after another Mac has it, to copy it from there.
  const isWaiting = copy.state === "waiting"
  const percentage = copyPercentage(copy)
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="truncate text-sm font-medium">{copy.node_name}</span>
      <LanguageModelProgress
        label={isWaiting ? "Waiting to start" : describeCopy(copy).replace(/ \d+%$/, "")}
        value={!isWaiting && percentage !== null ? `${percentage}%` : undefined}
        percentage={isWaiting ? null : percentage}
        detail={detailed ? (describeCopiedBytes(copy) ?? undefined) : undefined}
      />
    </div>
  )
}
