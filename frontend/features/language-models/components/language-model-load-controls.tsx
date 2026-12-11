"use client"

import { useState } from "react"
import { LoaderCircleIcon, PlayIcon, SquareIcon } from "lucide-react"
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

import type { LanguageModel } from "../language-model-types"

/**
 * Whether a model is loaded, on which Macs, and (for people with language_models.manage) Load and Unload.
 * A model loads only on Macs that have it on disk, and only where memory is free: otherwise "busy".
 */
export function LanguageModelLoadControls({ languageModel }: { languageModel: LanguageModel }) {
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

  return (
    <div className="flex flex-col items-start gap-1.5">
      {load ? (
        <div className="flex flex-col text-sm">
          <span className="flex items-center gap-1.5 font-medium">
            {load.state === "loading" ? <LoaderCircleIcon className="size-3.5 animate-spin" aria-hidden /> : null}
            {describeLoadState(load)}
          </span>
          <span className="text-xs text-muted-foreground">
            {load.shares.map((share) => `${share.node_name} (${share.memory_in_gigabytes} GB)`).join(", ")}
          </span>
        </div>
      ) : (
        <span className="text-sm text-muted-foreground">Not loaded</span>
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
