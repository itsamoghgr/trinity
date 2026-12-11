"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import {
  approveMacAccessRequest,
  deleteMacAccountFiles,
  fetchMacAccessRequests,
  fetchMacAccountOverview,
  fetchMyMacAccess,
  rejectMacAccessRequest,
  submitMacAccessRequest,
  takeAwayMacAccess,
} from "./mac-account-api"

/** The Macs create and lock accounts within a minute; the pages follow without reloading. */
const SECONDS_BETWEEN_REFRESHES = 30

const macAccountQueryKeys = {
  myAccess: ["mac-accounts", "me"] as const,
  requests: ["mac-accounts", "requests"] as const,
  overview: ["mac-accounts", "overview"] as const,
}

export function useMyMacAccess() {
  const session = useSession()
  return useQuery({
    queryKey: macAccountQueryKeys.myAccess,
    queryFn: fetchMyMacAccess,
    enabled: session.status === "signed-in",
    refetchInterval: SECONDS_BETWEEN_REFRESHES * 1000,
  })
}

export function useSubmitMacAccessRequest() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: submitMacAccessRequest,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: macAccountQueryKeys.myAccess }),
  })
}

/** Every request, newest first. Only loads for people with mac_accounts.manage. */
export function useMacAccessRequests() {
  const session = useSession()
  const canManage = useHasPermission("mac_accounts.manage")
  return useQuery({
    queryKey: macAccountQueryKeys.requests,
    queryFn: fetchMacAccessRequests,
    enabled: session.status === "signed-in" && canManage,
    refetchInterval: 60 * 1000,
  })
}

/** How many requests wait for a decision, for the badge in the side bar. */
export function usePendingMacAccessRequestCount(): number {
  const { data: requests = [] } = useMacAccessRequests()
  return requests.filter((request) => request.status === "pending").length
}

export function useMacAccountOverview() {
  const canManage = useHasPermission("mac_accounts.manage")
  return useQuery({
    queryKey: macAccountQueryKeys.overview,
    queryFn: fetchMacAccountOverview,
    enabled: canManage,
    refetchInterval: SECONDS_BETWEEN_REFRESHES * 1000,
  })
}

/** A decision or a change of access touches requests, accounts and people's permissions. */
function useReloadMacAccountsAndUsers() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["mac-accounts"] }),
      queryClient.invalidateQueries({ queryKey: ["users"] }),
    ])
}

export function useApproveMacAccessRequest() {
  return useMutation({ mutationFn: approveMacAccessRequest, onSuccess: useReloadMacAccountsAndUsers() })
}

export function useRejectMacAccessRequest() {
  return useMutation({ mutationFn: rejectMacAccessRequest, onSuccess: useReloadMacAccountsAndUsers() })
}

export function useTakeAwayMacAccess() {
  return useMutation({ mutationFn: takeAwayMacAccess, onSuccess: useReloadMacAccountsAndUsers() })
}

export function useDeleteMacAccountFiles() {
  return useMutation({ mutationFn: deleteMacAccountFiles, onSuccess: useReloadMacAccountsAndUsers() })
}
