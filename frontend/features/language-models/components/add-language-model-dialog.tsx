"use client"

import { useState } from "react"
import { ArrowLeftIcon, LockIcon, PlusIcon, SearchIcon } from "lucide-react"
import { toast } from "sonner"

import { LoadingSpinner } from "@/components/shared/loading-spinner"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import { formatCount, useAddLanguageModel, useCheckLanguageModel, useHuggingFaceSearch } from "../language-model-hooks"
import type { HuggingFaceSearchResult } from "../language-model-types"
import { LanguageModelCheckResult } from "./language-model-check-result"

/** "organisation/model", or a huggingface.co address: checked as it is, without searching. */
const PASTED_MODEL_PATTERN = /^((https?:\/\/)?(www\.)?huggingface\.co\/)?[A-Za-z0-9][\w.-]*\/[A-Za-z0-9][\w.-]*\/?$/i

function describeResult(result: HuggingFaceSearchResult): string {
  const parts = [
    result.estimated_memory_in_gigabytes ? `about ${result.estimated_memory_in_gigabytes} GB of memory` : "size unknown",
    result.quantization_bits ? `${result.quantization_bits}-bit` : null,
    `${formatCount(result.downloads)} downloads`,
    `${formatCount(result.likes)} likes`,
    result.last_modified
      ? `updated ${new Date(result.last_modified).toLocaleDateString(undefined, { month: "short", year: "numeric" })}`
      : null,
  ]
  return parts.filter(Boolean).join(", ")
}

/** How a model fits on the Macs, for its badge. Nothing is said while that is unknown. */
function describeFit(result: HuggingFaceSearchResult): string | null {
  if (result.fit === "one_mac") {
    return "Fits on one Mac"
  }
  if (result.fit === "several_macs") {
    return `Needs ${result.macs_needed} Macs`
  }
  if (result.fit === "too_big") {
    return "Too big for the Macs"
  }
  return null
}

/**
 * Search Hugging Face for an MLX model (or paste its name or address), choose one to check it, then add it.
 * Adding checks again on the server, so a model that changed in between is still refused if it is no
 * longer safe.
 */
export function AddLanguageModelDialog() {
  const [open, setOpen] = useState(false)
  const [typedText, setTypedText] = useState("")
  const [chosenRepository, setChosenRepository] = useState<string | null>(null)
  const search = useHuggingFaceSearch(chosenRepository === null ? typedText : "")
  const checkLanguageModel = useCheckLanguageModel()
  const addLanguageModel = useAddLanguageModel()
  const check = checkLanguageModel.data

  const trimmedText = typedText.trim()
  const looksPasted = PASTED_MODEL_PATTERN.test(trimmedText)
  const results = search.data ?? []
  const firstAddableResult = results.find((result) => !result.is_in_library)

  function changeOpen(isOpen: boolean) {
    setOpen(isOpen)
    if (!isOpen) {
      setTypedText("")
      setChosenRepository(null)
      checkLanguageModel.reset()
      addLanguageModel.reset()
    }
  }

  function choose(repository: string) {
    setChosenRepository(repository)
    addLanguageModel.reset()
    checkLanguageModel.mutate(repository)
  }

  function goBackToResults() {
    setChosenRepository(null)
    checkLanguageModel.reset()
    addLanguageModel.reset()
  }

  function submit(event: React.FormEvent) {
    event.preventDefault()
    if (chosenRepository === null) {
      // Enter checks a pasted name, or else the first result that is not in the library yet.
      if (looksPasted) {
        choose(trimmedText)
      } else if (firstAddableResult) {
        choose(firstAddableResult.hugging_face_repository)
      }
      return
    }
    if (!check?.can_be_added) {
      return
    }
    addLanguageModel.mutate(check.hugging_face_repository, {
      onSuccess: (languageModel) => {
        toast.success(`${languageModel.hugging_face_repository} was added to the library.`)
        changeOpen(false)
      },
    })
  }

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogTrigger asChild>
        <Button>
          <PlusIcon /> Add model
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <form onSubmit={submit} className="flex min-w-0 flex-col gap-5">
          <DialogHeader>
            <DialogTitle>Add a model from Hugging Face</DialogTitle>
            <DialogDescription>
              Trinity runs chat and text models in MLX format. Search by name: models that fit on the Macs come first,
              with the memory each needs. Choose one and Trinity checks it in full before adding it.
            </DialogDescription>
          </DialogHeader>

          {chosenRepository === null ? (
            <div className="flex min-w-0 flex-col gap-3">
              <Label htmlFor="hugging-face-search" className="sr-only">
                Search Hugging Face, or paste a model name or address
              </Label>
              <div className="relative">
                <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="hugging-face-search"
                  value={typedText}
                  onChange={(event) => setTypedText(event.target.value)}
                  placeholder="Search, for example qwen3 4bit, or paste a model address"
                  className="pr-9 pl-9"
                  spellCheck={false}
                  autoComplete="off"
                  maxLength={300}
                  autoFocus
                />
                {search.isSearching && trimmedText.length >= 2 ? (
                  <LoadingSpinner className="absolute top-1/2 right-3 -translate-y-1/2" />
                ) : null}
              </div>

              <div className="-mx-1 flex max-h-80 min-h-40 flex-col gap-1 overflow-y-auto px-1">
                {looksPasted ? (
                  <ResultButton
                    onClick={() => choose(trimmedText)}
                    title={`Check ${trimmedText.replace(/^(https?:\/\/)?(www\.)?huggingface\.co\//i, "").replace(/\/$/, "")}`}
                    detail="The model you pasted"
                  />
                ) : null}
                {trimmedText.length < 2 ? (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                    Type a model&rsquo;s name. The most downloaded MLX models come first.
                  </p>
                ) : search.error ? (
                  <p role="alert" className="px-3 py-6 text-center text-sm text-destructive">
                    {search.error.message}
                  </p>
                ) : search.data === undefined ? (
                  Array.from({ length: 4 }, (_, index) => <Skeleton key={index} className="h-14 w-full rounded-xl" />)
                ) : results.length === 0 && !search.isSearching ? (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                    No MLX chat or text model matches &ldquo;{search.searchText}&rdquo;. Try fewer words, or look on
                    huggingface.co/mlx-community and paste the address.
                  </p>
                ) : (
                  <ul
                    className={cn("flex flex-col gap-1", search.isSearching && "opacity-60")}
                    aria-label="Models found on Hugging Face"
                    aria-busy={search.isSearching}
                  >
                    {results.map((result) => (
                      <li key={result.hugging_face_repository}>
                        <ResultButton
                          onClick={() => choose(result.hugging_face_repository)}
                          disabled={result.is_in_library || result.fit === "too_big"}
                          title={result.hugging_face_repository}
                          detail={describeResult(result)}
                          badge={
                            <span className="flex shrink-0 flex-col items-end gap-1">
                              {result.is_in_library ? (
                                <Badge>In the library</Badge>
                              ) : describeFit(result) ? (
                                <Badge
                                  className={cn(
                                    result.fit === "one_mac" && "border-primary/40 text-primary",
                                    result.fit === "too_big" && "border-destructive/40 text-destructive"
                                  )}
                                >
                                  {describeFit(result)}
                                </Badge>
                              ) : null}
                              {result.is_gated && !result.is_in_library ? (
                                <Badge>
                                  <LockIcon className="size-3" /> Gated
                                </Badge>
                              ) : null}
                            </span>
                          }
                        />
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          ) : (
            <div className="flex min-w-0 flex-col gap-3">
              <div className="flex min-w-0 items-center gap-2">
                <Button type="button" variant="ghost" size="sm" onClick={goBackToResults}>
                  <ArrowLeftIcon /> Back to results
                </Button>
              </div>
              {checkLanguageModel.isPending ? (
                <div className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-3">
                  <p className="flex items-center gap-2 text-sm text-muted-foreground">
                    <LoadingSpinner /> Checking {chosenRepository}: its files, format and size
                  </p>
                  <Skeleton className="h-4 w-2/3" />
                  <Skeleton className="h-4 w-1/2" />
                </div>
              ) : check ? (
                <LanguageModelCheckResult check={check} />
              ) : null}
              {checkLanguageModel.error ? (
                <p role="alert" className="text-sm text-destructive">
                  {checkLanguageModel.error.message}
                </p>
              ) : null}
              {addLanguageModel.error ? (
                <p role="alert" className="text-sm text-destructive">
                  {addLanguageModel.error.message}
                </p>
              ) : null}
            </div>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => changeOpen(false)}>
              Cancel
            </Button>
            {chosenRepository !== null ? (
              <Button type="submit" disabled={!check?.can_be_added || addLanguageModel.isPending}>
                {addLanguageModel.isPending ? "Adding…" : "Add to library"}
              </Button>
            ) : null}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function Badge({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        "flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] whitespace-nowrap text-muted-foreground",
        className
      )}
    >
      {children}
    </span>
  )
}

type ResultButtonProps = {
  onClick: () => void
  title: string
  detail: string
  disabled?: boolean
  badge?: React.ReactNode
}

function ResultButton({ onClick, title, detail, disabled, badge }: ResultButtonProps) {
  const slashPosition = title.indexOf("/")
  const organisation = slashPosition > 0 ? title.slice(0, slashPosition + 1) : ""
  const name = slashPosition > 0 ? title.slice(slashPosition + 1) : title
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="flex w-full min-w-0 items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:cursor-default disabled:opacity-55 disabled:hover:bg-transparent"
    >
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate text-sm">
          <span className="text-muted-foreground">{organisation}</span>
          <span className="font-medium">{name}</span>
        </span>
        <span className="truncate text-xs text-muted-foreground tabular-nums">{detail}</span>
      </span>
      {badge}
    </button>
  )
}
