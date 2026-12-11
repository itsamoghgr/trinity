"use client"

import Link from "next/link"

import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { describeLoadState, useLanguageModelLoads } from "@/features/inference/inference-hooks"
import { describeCopy, useLanguageModels } from "@/features/language-models/language-model-hooks"
import { useHasAnyPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

import type { Node } from "../node-types"

/**
 * The library's models on this Mac: which are loaded here (and the memory they hold), and how each one's
 * download or copy is going. Shown once the Mac runs language models or has models on its disk.
 */
export function NodeModelsCard({ node }: { node: Node }) {
  const canSeeModels = useHasAnyPermission(["language_models.use", "language_models.add", "language_models.manage"])
  const { data: languageModels } = useLanguageModels()
  const { data: loads } = useLanguageModelLoads()

  if (!canSeeModels || !languageModels || !loads) {
    return null
  }
  const modelsHere = languageModels.flatMap((languageModel) => {
    const copy = languageModel.copies.find((candidate) => candidate.node_id === node.id)
    const load = loads.find((candidate) => candidate.language_model_id === languageModel.id)
    const share = load?.shares.find((candidate) => candidate.node_id === node.id)
    return copy || share ? [{ languageModel, copy, load: share ? load : undefined, share }] : []
  })
  if (!node.runs_language_models && modelsHere.length === 0) {
    return null
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Models on this Mac</CardTitle>
        <CardDescription>
          {node.thunderbolt_address
            ? `Copied between the Macs over Thunderbolt (${node.thunderbolt_address}).`
            : "No Thunderbolt cable found: this Mac downloads each model from Hugging Face itself."}
        </CardDescription>
        <CardAction>
          <Button asChild variant="outline" size="sm">
            <Link href="/models">Models</Link>
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {modelsHere.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            The library has no models yet. Models added on the Models page come to this Mac by themselves.
          </p>
        ) : (
          <ul className="flex flex-col divide-y">
            {modelsHere.map(({ languageModel, copy, load, share }) => (
              <li
                key={languageModel.id}
                className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-2.5 first:pt-0 last:pb-0"
              >
                <span className="min-w-0 flex-1 truncate text-sm font-medium">
                  {languageModel.hugging_face_repository}
                </span>
                {load && share ? (
                  <span className="text-sm">
                    {describeLoadState(load)}, {share.memory_in_gigabytes} GB here
                  </span>
                ) : null}
                {copy ? (
                  <span
                    className={cn("text-sm text-muted-foreground", copy.state === "failed" && "text-destructive")}
                    title={copy.problem ?? undefined}
                  >
                    {copy.state === "ready" ? "On disk" : describeCopy(copy)}
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
