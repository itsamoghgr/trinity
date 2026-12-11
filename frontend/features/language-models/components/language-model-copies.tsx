"use client"

import { cn } from "@/lib/utils"

import { describeCopy } from "../language-model-hooks"
import type { LanguageModelCopy } from "../language-model-types"

const STATE_COLORS: Record<LanguageModelCopy["state"], string> = {
  ready: "bg-emerald-600 dark:bg-emerald-400",
  downloading: "bg-amber-500",
  copying: "bg-amber-500",
  waiting: "bg-muted-foreground/40",
  failed: "bg-destructive",
}

/** Where a model is on each Mac's disk: one line per Mac, with how far its download or copy got. */
export function LanguageModelCopies({ copies }: { copies: LanguageModelCopy[] }) {
  if (copies.length === 0) {
    return <span className="text-sm text-muted-foreground">No Mac runs language models</span>
  }
  return (
    <ul className="flex flex-col gap-1">
      {copies.map((copy) => (
        <li key={copy.node_id} className="flex min-w-0 flex-col text-sm">
          <span className="flex items-center gap-2">
            <span className={cn("size-2 shrink-0 rounded-full", STATE_COLORS[copy.state])} aria-hidden />
            <span className="font-medium">{copy.node_name}</span>
            <span className="truncate text-muted-foreground">{describeCopy(copy)}</span>
          </span>
          {copy.state === "failed" && copy.problem ? (
            <span className="line-clamp-2 pl-4 text-xs text-destructive" title={copy.problem}>
              {copy.problem}
            </span>
          ) : null}
        </li>
      ))}
    </ul>
  )
}
