import { callBackend } from "@/lib/api-client"

import type { LanguageModel, LanguageModelCheck } from "./language-model-types"

export function fetchLanguageModels(): Promise<LanguageModel[]> {
  return callBackend<LanguageModel[]>("/api/language-models")
}

export function checkLanguageModel(huggingFaceRepository: string): Promise<LanguageModelCheck> {
  return callBackend<LanguageModelCheck>("/api/language-models/check", {
    method: "POST",
    body: { hugging_face_repository: huggingFaceRepository },
  })
}

export function addLanguageModel(huggingFaceRepository: string): Promise<LanguageModel> {
  return callBackend<LanguageModel>("/api/language-models", {
    method: "POST",
    body: { hugging_face_repository: huggingFaceRepository },
  })
}

export function removeLanguageModel(languageModelId: string): Promise<void> {
  return callBackend<void>(`/api/language-models/${languageModelId}`, { method: "DELETE" })
}
