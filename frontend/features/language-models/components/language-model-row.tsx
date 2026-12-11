"use client"

import { useState } from "react"
import { LockIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import { TableCell, TableRow } from "@/components/ui/table"

import { describeModelDetails, describeSize, useRemoveLanguageModel } from "../language-model-hooks"
import type { LanguageModel } from "../language-model-types"
import { LanguageModelCopies } from "./language-model-copies"
import { LanguageModelLoadControls } from "./language-model-load-controls"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  details: "hidden md:table-cell",
  copies: "hidden sm:table-cell",
  license: "hidden lg:table-cell",
  addedBy: "hidden xl:table-cell",
}

export function LanguageModelRow({ languageModel }: { languageModel: LanguageModel }) {
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const removeLanguageModel = useRemoveLanguageModel()
  const [organisation, modelName] = languageModel.hugging_face_repository.split("/")

  function confirmRemove() {
    removeLanguageModel.mutate(languageModel.id, {
      onSuccess: () => toast.success(`${languageModel.hugging_face_repository} was removed from the library.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow>
      <TableCell className="max-w-72 pl-4">
        <a
          href={`https://huggingface.co/${languageModel.hugging_face_repository}`}
          target="_blank"
          rel="noreferrer"
          className="flex min-w-0 flex-col hover:underline"
        >
          <span className="truncate font-medium">{modelName}</span>
          <span className="truncate text-xs text-muted-foreground">{organisation}</span>
        </a>
      </TableCell>
      <TableCell className={COLUMN_VISIBILITY.details}>
        <span className="text-sm">{describeModelDetails(languageModel)}</span>
      </TableCell>
      <TableCell>
        <div className="flex flex-col">
          <span>{languageModel.estimated_memory_in_gigabytes} GB</span>
          <span className="text-xs text-muted-foreground">
            {describeSize(languageModel.weights_size_in_bytes)} download
          </span>
        </div>
      </TableCell>
      <TableCell className={COLUMN_VISIBILITY.copies}>
        <LanguageModelCopies copies={languageModel.copies} />
      </TableCell>
      <TableCell>
        <LanguageModelLoadControls languageModel={languageModel} />
      </TableCell>
      <TableCell className={COLUMN_VISIBILITY.license}>
        <span className="flex items-center gap-1.5">
          {languageModel.license ?? "Not stated"}
          {languageModel.is_gated ? <LockIcon className="size-3.5 text-muted-foreground" aria-label="Gated" /> : null}
        </span>
      </TableCell>
      <TableCell className={COLUMN_VISIBILITY.addedBy}>
        <div className="flex flex-col">
          <span>{languageModel.added_by_full_name ?? "Someone who left"}</span>
          <span className="text-xs text-muted-foreground">
            {new Date(languageModel.created_at).toLocaleDateString(undefined, { dateStyle: "medium" })}
          </span>
        </div>
      </TableCell>
      <TableCell className="w-10 pr-4">
        {languageModel.can_be_removed_by_me ? (
          <>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => setIsConfirmOpen(true)}
              disabled={removeLanguageModel.isPending}
              aria-label={`Remove ${languageModel.hugging_face_repository}`}
            >
              <Trash2Icon />
            </Button>
            <ConfirmDialog
              open={isConfirmOpen}
              onOpenChange={setIsConfirmOpen}
              title={`Remove ${modelName}?`}
              description="It leaves the library, so nobody can chat with it or use it through the API, and the Macs delete their copies. It can be added again later."
              confirmLabel="Remove model"
              onConfirm={confirmRemove}
              isDestructive
            />
          </>
        ) : null}
      </TableCell>
    </TableRow>
  )
}
