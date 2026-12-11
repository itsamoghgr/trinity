"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { createApiKey, fetchAllApiKeys, fetchMyApiKeys, revokeApiKey } from "./api-key-api"

const apiKeyQueryKeys = {
  all: ["api-keys"] as const,
  mine: ["api-keys", "mine"] as const,
  everyones: ["api-keys", "everyone"] as const,
}

export function useMyApiKeys() {
  const session = useSession()
  return useQuery({ queryKey: apiKeyQueryKeys.mine, queryFn: fetchMyApiKeys, enabled: session.status === "signed-in" })
}

/** Everyone's keys, for people with language_models.manage (enabled: whether they have it). */
export function useEveryonesApiKeys(enabled: boolean) {
  const session = useSession()
  return useQuery({
    queryKey: apiKeyQueryKeys.everyones,
    queryFn: fetchAllApiKeys,
    enabled: enabled && session.status === "signed-in",
  })
}

export function useCreateApiKey() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createApiKey,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: apiKeyQueryKeys.all }),
  })
}

export function useRevokeApiKey() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: revokeApiKey,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: apiKeyQueryKeys.all }),
  })
}

/** "Expires 12 Mar 2027", "Expired 3 days ago"-style text for a key's expiry; "Never expires" for none. */
export function describeExpiry(expiresAt: string | null): { text: string; hasExpired: boolean } {
  if (expiresAt === null) {
    return { text: "Never expires", hasExpired: false }
  }
  const date = new Date(expiresAt)
  const dateText = date.toLocaleDateString(undefined, { dateStyle: "medium" })
  return date.getTime() <= Date.now()
    ? { text: `Expired ${dateText}`, hasExpired: true }
    : { text: `Expires ${dateText}`, hasExpired: false }
}

/** The address tools use as their OpenAI base URL: this portal's own address, with /v1. */
export function gatewayBaseUrl(): string {
  return typeof window === "undefined" ? "/v1" : `${window.location.origin}/v1`
}
