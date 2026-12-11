"use client"

import Link from "next/link"
import { BrainCircuitIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useLanguageModelLoads } from "@/features/inference/inference-hooks"
import { useLanguageModels } from "@/features/language-models/language-model-hooks"
import { cn } from "@/lib/utils"

import { ToolCard } from "./tool-card"

/** "mlx-community/Qwen3-4B-4bit" → "Qwen3-4B-4bit" */
function shortNameOf(huggingFaceRepository: string): string {
  return huggingFaceRepository.split("/").at(-1) ?? huggingFaceRepository
}

/** Which models answer right now, and how many more are in the library. */
export function ModelsToolCard() {
  const { data: models } = useLanguageModels()
  const { data: loads } = useLanguageModelLoads()
  const isLoading = models === undefined || loads === undefined

  let summary: string | undefined
  if (!isLoading) {
    if (models.length === 0) {
      summary = "The library is empty. Models are added from Hugging Face."
    } else if (loads.length === 0) {
      summary = `${models.length} in the library, none loaded. One loads on its first message.`
    } else {
      summary = `${loads.length} of ${models.length} loaded in memory`
    }
  }

  return (
    <ToolCard title="Models" href="/models" icon={BrainCircuitIcon} summary={summary}>
      {!isLoading && loads.length > 0 ? (
        <ul className="flex flex-col divide-y rounded-lg bg-muted/50">
          {loads.slice(0, 3).map((load) => (
            <li key={load.id} className="flex items-center gap-2 px-3 py-2 text-sm">
              <span
                aria-hidden
                className={cn(
                  "size-2 shrink-0 rounded-full",
                  load.state === "ready" ? "bg-running" : "animate-running-pulse bg-amber-500"
                )}
              />
              <span className="min-w-0 flex-1 truncate font-mono text-xs">
                {shortNameOf(load.hugging_face_repository)}
              </span>
              <span className="shrink-0 text-xs text-muted-foreground">
                {load.state === "ready" ? "ready" : "loading"}
              </span>
            </li>
          ))}
        </ul>
      ) : !isLoading ? (
        <Button asChild size="sm" variant="outline" className="self-start">
          <Link href="/models">{models.length === 0 ? "Open the library" : "See the models"}</Link>
        </Button>
      ) : null}
    </ToolCard>
  )
}
