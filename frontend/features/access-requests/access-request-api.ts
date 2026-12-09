import { callBackend } from "@/lib/api-client"

import type { AccessRequest, AccessRequestApproval, AccessRequestCreateRequest } from "./access-request-types"

/** Public: works without a login. The answer is the same whether or not the email already has an account. */
export function submitAccessRequest(request: AccessRequestCreateRequest): Promise<void> {
  return callBackend<void>("/api/access-requests", { method: "POST", body: request })
}

export function fetchAccessRequests(): Promise<AccessRequest[]> {
  return callBackend<AccessRequest[]>("/api/access-requests")
}

export function approveAccessRequest({
  accessRequestId,
  roleId,
}: {
  accessRequestId: string
  roleId: string
}): Promise<AccessRequestApproval> {
  return callBackend<AccessRequestApproval>(`/api/access-requests/${accessRequestId}/approve`, {
    method: "POST",
    body: { role_id: roleId },
  })
}

export function rejectAccessRequest(accessRequestId: string): Promise<AccessRequest> {
  return callBackend<AccessRequest>(`/api/access-requests/${accessRequestId}/reject`, { method: "POST" })
}
