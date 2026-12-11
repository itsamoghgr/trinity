"use client"

import { useState } from "react"
import { CircleIcon, LoaderCircleIcon, PlayIcon, SquareIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import {
  describeLoadState,
  useLanguageModelLoads,
  useLoadLanguageModel,
  useUnloadLanguageModel,
} from "@/features/inference/inference-hooks"
import { useHasPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

import type { LanguageModel } from "../language-model-types"
import { LanguageModelProgress } from "./language-model-progress"

/**
 * Whether a model is loaded, on which Macs, and (for people with language_models.manage) Load and Unload.
 * A model loads only on Macs that have it on disk, and only where memory is free: otherwise "busy".
 */
export function LanguageModelLoadControls({
  languageModel,
  layout = "column",
}: {
  languageModel: LanguageModel
  /** column: the status above its button (a table cell); row: side by side (the model's own page). */
  layout?: "column" | "row"
}) {
  const canManage = useHasPermission("language_models.manage")
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const { data: loads } = useLanguageModelLoads()
  const loadLanguageModel = useLoadLanguageModel()
  const unloadLanguageModel = useUnloadLanguageModel()
  const load = loads?.find((candidate) => candidate.language_model_id === languageModel.id)
  const hasReadyCopy = languageModel.copies.some((copy) => copy.state === "ready")
  const modelName = languageModel.hugging_face_repository.split("/")[1]

  function startLoading() {
    loadLanguageModel.mutate(languageModel.id, {
      onSuccess: (newLoad) =>
        toast.success(`Loading ${modelName} on ${newLoad.shares.map((share) => share.node_name).join(" and ")}.`),
      onError: (error) => toast.error(error.message),
    })
  }

  function confirmUnload() {
    if (!load) {
      return
    }
    unloadLanguageModel.mutate(load.id, {
      onSuccess: () => toast.success(`${modelName} was unloaded. Its memory is free again.`),
      onError: (error) => toast.error(error.message),
    })
  }

  const macsText = load?.shares.map((share) => `${share.node_name}, ${share.memory_in_gigabytes} GB`).join(" and ")
  const layerPercentage =
    load?.layers_loaded !== null && load?.layers_loaded !== undefined && load.total_layers
      ? Math.floor((load.layers_loaded / load.total_layers) * 100)
      : null

  return (
    <div
      className={cn(
        "flex min-w-0 gap-2",
        layout === "column" ? "flex-col items-start" : "flex-wrap items-center gap-x-4"
      )}
    >
      {load?.state === "loading" ? (
        <LanguageModelProgress
          className={layout === "column" ? "w-full max-w-56" : "w-64"}
          label="Loading into memory"
          value={load.total_layers ? `${load.layers_loaded ?? 0} of ${load.total_layers} layers` : undefined}
          percentage={layerPercentage}
          detail={macsText}
        />
      ) : load ? (
        <div className="flex min-w-0 flex-col text-sm">
          <span className="flex items-center gap-2 font-medium">
            <span className="size-2 shrink-0 animate-running-pulse rounded-full bg-running" aria-hidden />
            {describeLoadState(load)}
          </span>
          <span className="truncate pl-4 text-xs text-muted-foreground">{macsText}</span>
        </div>
      ) : (
        <span className="flex items-center gap-2 text-sm text-muted-foreground">
          <CircleIcon className="size-2 shrink-0" aria-hidden /> Not loaded
        </span>
      )}
      {canManage && load ? (
        <>
          <Button
            variant="outline"
            size="xs"
            onClick={() => setIsConfirmOpen(true)}
            disabled={unloadLanguageModel.isPending}
          >
            <SquareIcon /> Unload
          </Button>
          <ConfirmDialog
            open={isConfirmOpen}
            onOpenChange={setIsConfirmOpen}
            title={`Unload ${modelName}?`}
            description="Its memory goes back to the Macs for instances and other models. Anyone chatting with it is cut off."
            confirmLabel="Unload model"
            onConfirm={confirmUnload}
            isDestructive
          />
        </>
      ) : null}
      {canManage && !load ? (
        <Button
          variant="outline"
          size="xs"
          onClick={startLoading}
          disabled={!hasReadyCopy || loadLanguageModel.isPending}
          title={hasReadyCopy ? undefined : "It loads once a Mac has it on disk."}
        >
          {loadLanguageModel.isPending ? <LoaderCircleIcon className="animate-spin" /> : <PlayIcon />} Load
        </Button>
      ) : null}
    </div>
  )
}
