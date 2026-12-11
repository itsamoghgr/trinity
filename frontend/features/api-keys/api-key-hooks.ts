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

/** "Expires 12 Mar 2027", "Expired 3 days ago"-style text for a key's expiry; "No expiry" for none. */
export function describeExpiry(expiresAt: string | null): { text: string; hasExpired: boolean } {
  if (expiresAt === null) {
    return { text: "No expiry", hasExpired: false }
  }
  const date = new Date(expiresAt)
  const dateText = date.toLocaleDateString(undefined, { dateStyle: "medium" })
  return date.getTime() <= Date.now()
    ? { text: `Expired ${dateText}`, hasExpired: true }
    : { text: `Expires ${dateText}`, hasExpired: false }
}

const MINUTE_IN_MILLISECONDS = 60_000
const HOUR_IN_MILLISECONDS = 60 * MINUTE_IN_MILLISECONDS
const DAY_IN_MILLISECONDS = 24 * HOUR_IN_MILLISECONDS

/** "Never used", "Last used just now", "Last used 2h ago", "Last used yesterday", then the date. */
export function describeLastUse(lastUsedAt: string | null): { text: string; hasBeenUsed: boolean } {
  if (lastUsedAt === null) {
    return { text: "Never used", hasBeenUsed: false }
  }
  const date = new Date(lastUsedAt)
  const elapsed = Date.now() - date.getTime()
  let when: string
  if (elapsed < MINUTE_IN_MILLISECONDS) {
    when = "just now"
  } else if (elapsed < HOUR_IN_MILLISECONDS) {
    when = `${Math.floor(elapsed / MINUTE_IN_MILLISECONDS)}m ago`
  } else if (elapsed < DAY_IN_MILLISECONDS) {
    when = `${Math.floor(elapsed / HOUR_IN_MILLISECONDS)}h ago`
  } else if (elapsed < 2 * DAY_IN_MILLISECONDS) {
    when = "yesterday"
  } else {
    when = date.toLocaleDateString(undefined, { dateStyle: "medium" })
  }
  return { text: `Last used ${when}`, hasBeenUsed: true }
}

/** The address tools use as their OpenAI base URL: this portal's own address, with /v1. */
export function gatewayBaseUrl(): string {
  return typeof window === "undefined" ? "/v1" : `${window.location.origin}/v1`
}
