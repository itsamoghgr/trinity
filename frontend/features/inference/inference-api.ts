import { callBackend } from "@/lib/api-client"

import type { LanguageModelLoad, MacMemory, Usage, UsageScope } from "./inference-types"

export function fetchLanguageModelLoads(): Promise<LanguageModelLoad[]> {
  return callBackend<LanguageModelLoad[]>("/api/inference/loads")
}

export function loadLanguageModel(languageModelId: string): Promise<LanguageModelLoad> {
  return callBackend<LanguageModelLoad>("/api/inference/loads", {
    method: "POST",
    body: { language_model_id: languageModelId },
  })
}

export function unloadLanguageModel(loadId: string): Promise<void> {
  return callBackend<void>(`/api/inference/loads/${loadId}`, { method: "DELETE" })
}

export function fetchUsage(scope: UsageScope): Promise<Usage> {
  return callBackend<Usage>(`/api/inference/usage?scope=${scope}`)
}

export function fetchMemorySplit(): Promise<MacMemory[]> {
  return callBackend<MacMemory[]>("/api/inference/memory")
}
