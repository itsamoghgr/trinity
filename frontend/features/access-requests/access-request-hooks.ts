"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import {
  approveAccessRequest,
  fetchAccessRequests,
  rejectAccessRequest,
  submitAccessRequest,
} from "./access-request-api"

/** New requests show up without reloading the page. */
const SECONDS_BETWEEN_REFRESHES = 60

const accessRequestQueryKeys = {
  allRequests: ["access-requests"] as const,
}

export function useSubmitAccessRequest() {
  return useMutation({ mutationFn: submitAccessRequest })
}

/** Every request, newest first. Only loads for people who review requests. */
export function useAccessRequests() {
  const session = useSession()
  const canReviewRequests = useHasPermission("access_requests.review")
  return useQuery({
    queryKey: accessRequestQueryKeys.allRequests,
    queryFn: fetchAccessRequests,
    enabled: session.status === "signed-in" && canReviewRequests,
    refetchInterval: SECONDS_BETWEEN_REFRESHES * 1000,
  })
}

/** How many requests wait for a decision, for the badge in the sidebar. */
export function usePendingAccessRequestCount(): number {
  const { data: accessRequests = [] } = useAccessRequests()
  return accessRequests.filter((accessRequest) => accessRequest.status === "pending").length
}

/** Approving creates a user, so both lists are reloaded. */
function useReloadRequestsAndUsers() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: accessRequestQueryKeys.allRequests }),
      queryClient.invalidateQueries({ queryKey: ["users"] }),
    ])
}

export function useApproveAccessRequest() {
  return useMutation({ mutationFn: approveAccessRequest, onSuccess: useReloadRequestsAndUsers() })
}

export function useRejectAccessRequest() {
  return useMutation({ mutationFn: rejectAccessRequest, onSuccess: useReloadRequestsAndUsers() })
}
