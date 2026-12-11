"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import {
  fetchLanguageModelLoads,
  fetchMemorySplit,
  fetchUsage,
  loadLanguageModel,
  unloadLanguageModel,
} from "./inference-api"
import type { UsageScope } from "./inference-types"

const inferenceQueryKeys = {
  loads: ["language-model-loads"] as const,
  memory: ["language-model-memory"] as const,
  usage: (scope: UsageScope) => ["language-model-usage", scope] as const,
}

/** The loaded models. Followed every 5 seconds while one is loading, else every 30. */
export function useLanguageModelLoads() {
  const session = useSession()
  return useQuery({
    queryKey: inferenceQueryKeys.loads,
    queryFn: fetchLanguageModelLoads,
    enabled: session.status === "signed-in",
    refetchInterval: (query) => (query.state.data?.some((load) => load.state === "loading") ? 5_000 : 30_000),
  })
}

export function useLoadLanguageModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: loadLanguageModel,
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: inferenceQueryKeys.loads }),
        queryClient.invalidateQueries({ queryKey: inferenceQueryKeys.memory }),
      ]),
  })
}

export function useUnloadLanguageModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: unloadLanguageModel,
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: inferenceQueryKeys.loads }),
        queryClient.invalidateQueries({ queryKey: inferenceQueryKeys.memory }),
      ]),
  })
}

/** Requests and tokens of the last 30 days: mine, or (language_models.manage) everyone's. */
export function useUsage(scope: UsageScope) {
  const session = useSession()
  return useQuery({
    queryKey: inferenceQueryKeys.usage(scope),
    queryFn: () => fetchUsage(scope),
    enabled: session.status === "signed-in",
  })
}

/** Each Mac's memory split; followed every 30 seconds. */
export function useMemorySplit() {
  const session = useSession()
  return useQuery({
    queryKey: inferenceQueryKeys.memory,
    queryFn: fetchMemorySplit,
    enabled: session.status === "signed-in",
    refetchInterval: 30_000,
  })
}

/** "1.2M", "34K", "812" for a number of tokens. */
export function formatTokenCount(count: number): string {
  if (count >= 1_000_000) {
    return `${(count / 1_000_000).toFixed(count >= 10_000_000 ? 0 : 1)}M`
  }
  if (count >= 1_000) {
    return `${(count / 1_000).toFixed(count >= 10_000 ? 0 : 1)}K`
  }
  return String(count)
}

/** "Loading 12 of 36 layers", "Ready", for a loaded model. */
export function describeLoadState(load: {
  state: "loading" | "ready"
  layers_loaded: number | null
  total_layers: number | null
}): string {
  if (load.state === "ready") {
    return "Ready"
  }
  if (load.layers_loaded !== null && load.total_layers) {
    return `Loading ${load.layers_loaded} of ${load.total_layers} layers`
  }
  return "Loading"
}
