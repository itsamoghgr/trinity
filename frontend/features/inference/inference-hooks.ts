"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { fetchLanguageModelLoads, loadLanguageModel, unloadLanguageModel } from "./inference-api"

const inferenceQueryKeys = {
  loads: ["language-model-loads"] as const,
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
    onSettled: () => queryClient.invalidateQueries({ queryKey: inferenceQueryKeys.loads }),
  })
}

export function useUnloadLanguageModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: unloadLanguageModel,
    onSettled: () => queryClient.invalidateQueries({ queryKey: inferenceQueryKeys.loads }),
  })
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
