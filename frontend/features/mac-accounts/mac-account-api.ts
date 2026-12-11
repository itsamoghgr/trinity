import { callBackend } from "@/lib/api-client"

import type { MacAccessRequest, MacAccountOverview, MyMacAccess } from "./mac-account-types"

export function fetchMyMacAccess(): Promise<MyMacAccess> {
  return callBackend<MyMacAccess>("/api/mac-accounts/me")
}

export function submitMacAccessRequest(reason: string): Promise<MacAccessRequest> {
  return callBackend<MacAccessRequest>("/api/mac-accounts/requests", { method: "POST", body: { reason } })
}

export function fetchMacAccessRequests(): Promise<MacAccessRequest[]> {
  return callBackend<MacAccessRequest[]>("/api/mac-accounts/requests")
}

export function approveMacAccessRequest(requestId: string): Promise<MacAccessRequest> {
  return callBackend<MacAccessRequest>(`/api/mac-accounts/requests/${requestId}/approve`, { method: "POST" })
}

export function rejectMacAccessRequest(requestId: string): Promise<MacAccessRequest> {
  return callBackend<MacAccessRequest>(`/api/mac-accounts/requests/${requestId}/reject`, { method: "POST" })
}

export function fetchMacAccountOverview(): Promise<MacAccountOverview> {
  return callBackend<MacAccountOverview>("/api/mac-accounts")
}

export function takeAwayMacAccess(macAccountId: string): Promise<void> {
  return callBackend<void>(`/api/mac-accounts/${macAccountId}/take-away-access`, { method: "POST" })
}

export function deleteMacAccountFiles(macAccountId: string): Promise<void> {
  return callBackend<void>(`/api/mac-accounts/${macAccountId}/delete-files`, { method: "POST" })
}
