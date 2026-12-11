"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { addLanguageModel, checkLanguageModel, fetchLanguageModels, removeLanguageModel } from "./language-model-api"
import type { LanguageModelCopy } from "./language-model-types"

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
    // Followed every 10 seconds while a Mac is downloading or copying a model, else every minute.
    refetchInterval: (query) =>
      query.state.data?.some((model) =>
        model.copies.some((copy) => copy.state === "downloading" || copy.state === "copying")
      )
        ? 10_000
        : 60_000,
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

/** "Ready", "Downloading 45%", "Copying from mac-studio-1 12%", for a model on one Mac. */
export function describeCopy(copy: LanguageModelCopy): string {
  const percentage =
    copy.bytes_total && copy.bytes_total > 0 ? ` ${Math.floor((copy.bytes_done / copy.bytes_total) * 100)}%` : ""
  switch (copy.state) {
    case "ready":
      return "Ready"
    case "downloading":
      return `Downloading${percentage}`
    case "copying":
      return `Copying from ${copy.source_node_name ?? "another Mac"}${percentage}`
    case "failed":
      return "Failed"
    default:
      return "Waiting for another Mac"
  }
}
