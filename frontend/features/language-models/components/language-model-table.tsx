"use client"

import { useState } from "react"
import { BrainCircuitIcon, SearchIcon, SearchXIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useModelSpeeds } from "@/features/inference/inference-hooks"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { useLanguageModels } from "../language-model-hooks"
import { AddLanguageModelDialog } from "./add-language-model-dialog"
import { COLUMN_VISIBILITY, LanguageModelRow } from "./language-model-row"

/** The model library, with search, and Add model for people with language_models.add. */
export function LanguageModelTable() {
  const canAddModels = useHasPermission("language_models.add")
  const [searchText, setSearchText] = useState("")
  const { data: languageModels, isPending, error } = useLanguageModels()
  const { data: speeds } = useModelSpeeds()

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }
  if (languageModels.length === 0) {
    return (
      <EmptyState
        icon={BrainCircuitIcon}
        title="No models yet"
        description={
          canAddModels
            ? "Add a model from Hugging Face. Trinity checks it is safe and fits on the Macs first."
            : "Nobody has added a model yet. Ask an admin for the one you need."
        }
        action={canAddModels ? <AddLanguageModelDialog /> : undefined}
      />
    )
  }

  const search = searchText.trim().toLowerCase()
  const matchingModels = languageModels.filter((languageModel) =>
    [languageModel.hugging_face_repository, languageModel.architecture].some((value) =>
      value.toLowerCase().includes(search)
    )
  )

  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        <span className="mr-auto text-sm font-medium">
          {languageModels.length} {languageModels.length === 1 ? "model" : "models"}
        </span>
        <div className="relative w-full sm:w-64">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            placeholder="Search models"
            aria-label="Search models"
            className="pl-9"
          />
        </div>
        {canAddModels ? <AddLanguageModelDialog /> : null}
      </div>
      {matchingModels.length === 0 ? (
        <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <SearchXIcon className="size-6" />
          No model matches &ldquo;{searchText}&rdquo;.
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">Model</TableHead>
              <TableHead className={COLUMN_VISIBILITY.copies}>On the Macs</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className={COLUMN_VISIBILITY.speed}>Speed</TableHead>
              <TableHead className="w-20 pr-4">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {matchingModels.map((languageModel) => (
              <LanguageModelRow
                key={languageModel.id}
                languageModel={languageModel}
                speed={speeds?.find((speed) => speed.language_model_id === languageModel.id)}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  )
}
