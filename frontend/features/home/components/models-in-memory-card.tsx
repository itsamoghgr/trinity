"use client"

import Link from "next/link"

import { Skeleton } from "@/components/ui/skeleton"
import {
  describeLoadState,
  formatDuration,
  formatTokensPerSecond,
  useLanguageModelLoads,
  useModelSpeeds,
} from "@/features/inference/inference-hooks"
import type { ModelSpeedSummary } from "@/features/inference/inference-types"
import { useLanguageModels } from "@/features/language-models/language-model-hooks"
import { useHasAnyPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

const MODELS_SHOWN = 3

/** "mlx-community/Qwen3-4B-4bit" → "Qwen3-4B-4bit" */
function shortNameOf(huggingFaceRepository: string): string {
  return huggingFaceRepository.split("/").at(-1) ?? huggingFaceRepository
}

/** "42.1 tokens/s, 0.3 s to the first", or nothing while there is nothing measured. */
function describeSpeed(speed: ModelSpeedSummary | undefined): string | null {
  if (!speed || speed.tokens_per_second === null) {
    return null
  }
  const firstToken =
    speed.median_time_to_first_token_in_milliseconds === null
      ? ""
      : `, ${formatDuration(speed.median_time_to_first_token_in_milliseconds)} to the first`
  return `${formatTokensPerSecond(speed.tokens_per_second)} tokens/s${firstToken}`
}

/** Only for people who may use, add or manage the models: the data behind it is theirs to see. */
export function ModelsInMemoryCard() {
  const canSeeModels = useHasAnyPermission(["language_models.use", "language_models.add", "language_models.manage"])
  return canSeeModels ? <ModelsInMemoryCardContent /> : null
}

/** The models in memory now, each with how far it has loaded and how fast it answered this week. With none
 * in memory, the library's models and their speed instead. */
function ModelsInMemoryCardContent() {
  const { data: models } = useLanguageModels()
  const { data: loads } = useLanguageModelLoads()
  const { data: speeds } = useModelSpeeds()

  if (!models || !loads) {
    return <Skeleton className="h-56 w-full rounded-3xl" />
  }

  const speedsByModel = new Map((speeds ?? []).map((speed) => [speed.language_model_id, speed]))
  const loadedModelIds = new Set(loads.map((load) => load.language_model_id))
  const rows =
    loads.length > 0
      ? loads.map((load) => ({
          id: load.language_model_id,
          name: shortNameOf(load.hugging_face_repository),
          state: describeLoadState(load),
          isReady: load.state === "ready",
          loadedPercentage:
            load.state === "loading" && load.layers_loaded !== null && load.total_layers
              ? Math.round((load.layers_loaded / load.total_layers) * 100)
              : null,
        }))
      : models.map((model) => ({
          id: model.id,
          name: shortNameOf(model.hugging_face_repository),
          state: "Not loaded",
          isReady: false,
          loadedPercentage: null,
        }))
  const notLoadedCount = models.filter((model) => !loadedModelIds.has(model.id)).length

  return (
    <section className="flex h-full flex-col gap-4 rounded-3xl bg-card p-5 glass-surface">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">{loads.length > 0 ? "Models in memory" : "Models"}</h2>
        <Link href="/models" className="text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
          {models.length} in the library
        </Link>
      </div>

      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          The library is empty.{" "}
          <Link href="/models" className="font-medium text-primary underline-offset-4 hover:underline">
            Add a model
          </Link>{" "}
          from Hugging Face.
        </p>
      ) : (
        <ul className="flex flex-col gap-3">
          {rows.slice(0, MODELS_SHOWN).map((row) => {
            const speed = describeSpeed(speedsByModel.get(row.id))
            return (
              <li key={row.id} className="flex flex-col gap-1">
                <div className="flex items-center gap-2">
                  <span
                    aria-hidden
                    className={cn(
                      "size-2 shrink-0 rounded-full",
                      row.isReady
                        ? "bg-running"
                        : row.state === "Not loaded"
                          ? "bg-muted-foreground/40"
                          : "animate-running-pulse bg-primary"
                    )}
                  />
                  <Link
                    href={`/models/${row.id}`}
                    className="min-w-0 flex-1 truncate text-sm font-medium underline-offset-4 hover:underline"
                  >
                    {row.name}
                  </Link>
                  <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{row.state}</span>
                </div>
                {row.loadedPercentage !== null ? (
                  <div className="ml-4 h-1 overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-primary transition-[width] duration-500 motion-reduce:transition-none"
                      style={{ width: `${row.loadedPercentage}%` }}
                    />
                  </div>
                ) : null}
                <p className="ml-4 text-xs text-muted-foreground tabular-nums">
                  {speed ?? "No answers this week yet"}
                </p>
              </li>
            )
          })}
        </ul>
      )}

      <p className="mt-auto text-xs text-muted-foreground">
        {loads.length === 0
          ? "None in memory. A model loads on its first message."
          : notLoadedCount > 0
            ? `${notLoadedCount} more in the library, loading on their first message.`
            : "Every model in the library is in memory."}
      </p>
    </section>
  )
}
