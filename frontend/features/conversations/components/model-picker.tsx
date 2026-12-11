"use client"

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useLanguageModelLoads } from "@/features/inference/inference-hooks"
import { useLanguageModels } from "@/features/language-models/language-model-hooks"
import { cn } from "@/lib/utils"

type ModelPickerProps = {
  /** The chosen model's id, or null for none yet. */
  value: string | null
  onChange: (languageModelId: string) => void
  disabled?: boolean
  className?: string
}

/** The library's models; a dot marks those loaded now, which answer at once. The others load on the first
 * message, which takes a minute or two. */
export function ModelPicker({ value, onChange, disabled = false, className }: ModelPickerProps) {
  const { data: languageModels } = useLanguageModels()
  const { data: loads } = useLanguageModelLoads()
  const loadedIds = new Set(loads?.filter((load) => load.state === "ready").map((load) => load.language_model_id))

  return (
    <Select value={value ?? undefined} onValueChange={onChange} disabled={disabled || !languageModels}>
      <SelectTrigger
        size="sm"
        className={cn("max-w-64 min-w-0 rounded-full border-transparent bg-muted/60 shadow-none", className)}
        aria-label="Model"
      >
        <SelectValue placeholder={languageModels?.length === 0 ? "No models in the library" : "Choose a model"} />
      </SelectTrigger>
      <SelectContent>
        {languageModels?.map((languageModel) => (
          <SelectItem key={languageModel.id} value={languageModel.id}>
            <span
              className={cn(
                "size-1.5 shrink-0 rounded-full",
                loadedIds.has(languageModel.id) ? "bg-primary" : "bg-transparent"
              )}
              aria-hidden
            />
            <span className="truncate">{languageModel.hugging_face_repository.split("/").at(-1)}</span>
            <span className="sr-only">{loadedIds.has(languageModel.id) ? "(loaded)" : "(loads on first message)"}</span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
