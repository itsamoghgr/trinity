"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { addLanguageModel, checkLanguageModel, fetchLanguageModels, removeLanguageModel } from "./language-model-api"

const languageModelQueryKeys = {
  library: ["language-models"] as const,
}

const BYTES_IN_A_GIGABYTE = 1024 ** 3

export function useLanguageModels() {
  const session = useSession()
  return useQuery({
    queryKey: languageModelQueryKeys.library,
    queryFn: fetchLanguageModels,
    enabled: session.status === "signed-in",
  })
}

/** Asks Trinity what it finds out about a Hugging Face model; nothing is saved. */
export function useCheckLanguageModel() {
  return useMutation({ mutationFn: checkLanguageModel })
}

export function useAddLanguageModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: addLanguageModel,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: languageModelQueryKeys.library }),
  })
}

export function useRemoveLanguageModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: removeLanguageModel,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: languageModelQueryKeys.library }),
  })
}

/** "2.1 GB" for the download size of a model's weights. */
export function describeSize(sizeInBytes: number): string {
  const gigabytes = sizeInBytes / BYTES_IN_A_GIGABYTE
  return `${gigabytes < 10 ? gigabytes.toFixed(1) : Math.round(gigabytes)} GB`
}

/** "qwen3 · 4-bit · 41K context", from what is known about a model. */
export function describeModelDetails(model: {
  architecture: string | null
  quantization_bits: number | null
  context_length: number | null
}): string {
  const parts = [model.architecture ?? "unknown architecture"]
  parts.push(model.quantization_bits ? `${model.quantization_bits}-bit` : "not quantized")
  if (model.context_length) {
    parts.push(`${Math.round(model.context_length / 1000)}K context`)
  }
  return parts.join(" · ")
}
