"use client"

import { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { ChevronRightIcon, LockIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import { TableCell, TableRow } from "@/components/ui/table"
import { formatDuration, formatTokensPerSecond } from "@/features/inference/inference-hooks"
import type { ModelSpeedSummary } from "@/features/inference/inference-types"

import { listModelDetails, useRemoveLanguageModel } from "../language-model-hooks"
import type { LanguageModel } from "../language-model-types"
import { LanguageModelCopies } from "./language-model-copies"
import { LanguageModelLoadControls } from "./language-model-load-controls"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  copies: "hidden md:table-cell",
  speed: "hidden lg:table-cell",
}

type LanguageModelRowProps = {
  languageModel: LanguageModel
  /** Its speed over the last 7 days; undefined while not known, or when nobody asked it anything. */
  speed: ModelSpeedSummary | undefined
}

/** One model of the library. The whole row opens the model's own page; its buttons do only their own job. */
export function LanguageModelRow({ languageModel, speed }: LanguageModelRowProps) {
  const router = useRouter()
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const removeLanguageModel = useRemoveLanguageModel()
  const [organisation, modelName] = languageModel.hugging_face_repository.split("/")
  const pageAddress = `/models/${languageModel.id}`

  function confirmRemove() {
    removeLanguageModel.mutate(languageModel.id, {
      onSuccess: () => toast.success(`${languageModel.hugging_face_repository} was removed from the library.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow className="cursor-pointer align-top" onClick={() => router.push(pageAddress)}>
      <TableCell className="max-w-80 py-4 pl-4">
        <div className="flex min-w-0 flex-col gap-1.5">
          <Link
            href={pageAddress}
            onClick={(event) => event.stopPropagation()}
            className="flex min-w-0 flex-col rounded-sm focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            <span className="truncate font-semibold tracking-[-0.01em]">{modelName}</span>
            <span className="truncate text-xs text-muted-foreground">{organisation}</span>
          </Link>
          <ul className="flex flex-wrap gap-1" aria-label="Details">
            {listModelDetails(languageModel).map((detail) => (
              <li key={detail} className="rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">
                {detail}
              </li>
            ))}
            <li className="rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">
              {languageModel.estimated_memory_in_gigabytes} GB memory
            </li>
            {languageModel.is_gated ? (
              <li className="flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">
                <LockIcon className="size-2.5" aria-hidden /> Gated
              </li>
            ) : null}
          </ul>
        </div>
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.copies} w-56 py-4`}>
        <LanguageModelCopies copies={languageModel.copies} />
      </TableCell>
      <TableCell className="w-60 py-4" onClick={(event) => event.stopPropagation()}>
        <LanguageModelLoadControls languageModel={languageModel} />
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.speed} w-36 py-4`}>
        <SpeedSummary speed={speed} />
      </TableCell>
      <TableCell className="w-20 py-4 pr-4" onClick={(event) => event.stopPropagation()}>
        <div className="flex items-center justify-end gap-1">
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
          <ChevronRightIcon className="size-4 text-muted-foreground" aria-hidden />
        </div>
      </TableCell>
    </TableRow>
  )
}

/** "42.3 tokens/s" and how many requests this week; a quiet dash when nobody asked it anything yet. */
function SpeedSummary({ speed }: { speed: ModelSpeedSummary | undefined }) {
  if (!speed || speed.requests === 0) {
    return <span className="text-sm text-muted-foreground">No requests this week</span>
  }
  return (
    <div className="flex flex-col">
      {speed.tokens_per_second !== null ? (
        <span className="text-sm">
          <span className="font-semibold tabular-nums">{formatTokensPerSecond(speed.tokens_per_second)}</span>{" "}
          <span className="text-muted-foreground">tokens/s</span>
        </span>
      ) : null}
      <span className="text-xs text-muted-foreground tabular-nums">
        {speed.requests.toLocaleString()} {speed.requests === 1 ? "request" : "requests"} this week
      </span>
      {speed.median_time_to_first_token_in_milliseconds !== null ? (
        <span className="text-xs text-muted-foreground tabular-nums">
          First token in {formatDuration(speed.median_time_to_first_token_in_milliseconds)}
        </span>
      ) : null}
    </div>
  )
}
