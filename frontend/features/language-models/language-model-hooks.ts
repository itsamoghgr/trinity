"use client"

import { useEffect, useState } from "react"
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"
import { ApiError } from "@/lib/api-client"

import {
  addLanguageModel,
  checkLanguageModel,
  fetchLanguageModel,
  fetchLanguageModels,
  removeLanguageModel,
  searchHuggingFace,
} from "./language-model-api"
import type { LanguageModel, LanguageModelCopy } from "./language-model-types"

const languageModelQueryKeys = {
  library: ["language-models"] as const,
  one: (languageModelId: string) => ["language-models", languageModelId] as const,
  search: (searchText: string) => ["hugging-face-search", searchText] as const,
}

/** Hugging Face is asked once typing stops for this long, not on every key. */
const SEARCH_PAUSE_IN_MILLISECONDS = 300
const SHORTEST_SEARCH = 2

const BYTES_IN_A_GIGABYTE = 1024 ** 3
/** While a model is on its way to a Mac, the Macs report every 2 seconds; the portal follows at that pace. */
const FOLLOWING_INTERVAL = 2_000
const RESTING_INTERVAL = 60_000

/** The model is still on its way to at least one Mac (waiting, downloading or copying). */
export function isComingToSomeMac(languageModel: LanguageModel): boolean {
  return languageModel.copies.some((copy) => copy.state !== "ready" && copy.state !== "failed")
}

export function useLanguageModels() {
  const session = useSession()
  return useQuery({
    queryKey: languageModelQueryKeys.library,
    queryFn: fetchLanguageModels,
    enabled: session.status === "signed-in",
    refetchInterval: (query) =>
      query.state.data?.some(isComingToSomeMac) ? FOLLOWING_INTERVAL : RESTING_INTERVAL,
  })
}

/** One model, for its own page; followed every 2 seconds while it is on its way to a Mac. */
export function useLanguageModel(languageModelId: string) {
  const session = useSession()
  return useQuery({
    queryKey: languageModelQueryKeys.one(languageModelId),
    queryFn: () => fetchLanguageModel(languageModelId),
    enabled: session.status === "signed-in",
    refetchInterval: (query) =>
      query.state.data && isComingToSomeMac(query.state.data) ? FOLLOWING_INTERVAL : RESTING_INTERVAL,
    retry: (failureCount, error) => !isLanguageModelNotFound(error) && failureCount < 2,
  })
}

/** The model is not in the library (removed, or a wrong address). */
export function isLanguageModelNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

/** MLX text models on Hugging Face whose name matches what is typed, most downloaded first. Asks once typing
 * pauses; the last results stay shown while the next ones come. Nothing is asked below two characters. */
export function useHuggingFaceSearch(typedText: string) {
  const [searchText, setSearchText] = useState(typedText.trim())
  useEffect(() => {
    const timer = window.setTimeout(() => setSearchText(typedText.trim()), SEARCH_PAUSE_IN_MILLISECONDS)
    return () => window.clearTimeout(timer)
  }, [typedText])
  const query = useQuery({
    queryKey: languageModelQueryKeys.search(searchText),
    queryFn: () => searchHuggingFace(searchText),
    enabled: searchText.length >= SHORTEST_SEARCH,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60 * 1000,
  })
  const isWaitingForTypingToPause = typedText.trim() !== searchText
  return { ...query, searchText, isSearching: query.isFetching || isWaitingForTypingToPause }
}

/** For the model's facts: whether API callers (coding assistants, agents) can give it tools. */
export function describeToolSupport(supportsTools: boolean | null): string {
  if (supportsTools === null) {
    return "Not known yet"
  }
  return supportsTools ? "Yes, it can call functions" : "No: requests with tools are refused"
}

/** "1.2M", "34K", "812" for downloads and likes. */
export function formatCount(count: number): string {
  if (count >= 1_000_000) {
    return `${(count / 1_000_000).toFixed(count >= 10_000_000 ? 0 : 1)}M`
  }
  if (count >= 1_000) {
    return `${(count / 1_000).toFixed(count >= 10_000 ? 0 : 1)}K`
  }
  return String(count)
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
    onSuccess: (_, languageModelId) => {
      queryClient.removeQueries({ queryKey: languageModelQueryKeys.one(languageModelId) })
      return queryClient.invalidateQueries({ queryKey: languageModelQueryKeys.library, exact: true })
    },
  })
}

/** "2.1 GB" for the download size of a model's weights. */
export function describeSize(sizeInBytes: number): string {
  const gigabytes = sizeInBytes / BYTES_IN_A_GIGABYTE
  return `${gigabytes < 10 ? gigabytes.toFixed(1) : Math.round(gigabytes)} GB`
}

/** ["qwen3", "4-bit", "41K context"], what is known about a model, each shown as its own tag. */
export function listModelDetails(model: {
  architecture: string | null
  quantization_bits: number | null
  context_length: number | null
}): string[] {
  const parts = [model.architecture ?? "unknown architecture"]
  parts.push(model.quantization_bits ? `${model.quantization_bits}-bit` : "not quantized")
  if (model.context_length) {
    parts.push(`${formatContextLength(model.context_length)} context`)
  }
  return parts
}

/** "qwen3 · 4-bit · 41K context", from what is known about a model, in one line. */
export function describeModelDetails(model: {
  architecture: string | null
  quantization_bits: number | null
  context_length: number | null
}): string {
  return listModelDetails(model).join(" · ")
}

/** "41K" for 40960 tokens; "131K" for 131072. */
export function formatContextLength(tokens: number): string {
  return tokens >= 1000 ? `${Math.round(tokens / 1000)}K` : String(tokens)
}

/** How far a copy got, 0 to 100, or null when its size is not known yet. */
export function copyPercentage(copy: LanguageModelCopy): number | null {
  if (copy.state === "ready") {
    return 100
  }
  return copy.bytes_total && copy.bytes_total > 0
    ? Math.min(100, Math.floor((copy.bytes_done / copy.bytes_total) * 100))
    : null
}

/** "1.2 of 2.1 GB" while a copy is coming. */
export function describeCopiedBytes(copy: LanguageModelCopy): string | null {
  if (!copy.bytes_total || copy.state === "ready") {
    return null
  }
  return `${describeSize(copy.bytes_done).replace(" GB", "")} of ${describeSize(copy.bytes_total)}`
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
