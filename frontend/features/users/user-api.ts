import { callBackend } from "@/lib/api-client"

import type { InviteLink, User, UserInviteRequest } from "./user-types"

export function fetchUsers(): Promise<User[]> {
  return callBackend<User[]>("/api/users")
}

export function inviteUser(request: UserInviteRequest): Promise<InviteLink> {
  return callBackend<InviteLink>("/api/users", { method: "POST", body: request })
}

export function changeUserRole({ userId, roleId }: { userId: string; roleId: string }): Promise<User> {
  return callBackend<User>(`/api/users/${userId}/role`, { method: "PATCH", body: { role_id: roleId } })
}

export function disableUser(userId: string): Promise<User> {
  return callBackend<User>(`/api/users/${userId}/disable`, { method: "POST" })
}

export function enableUser(userId: string): Promise<User> {
  return callBackend<User>(`/api/users/${userId}/enable`, { method: "POST" })
}

export function generateNewInviteLink(userId: string): Promise<InviteLink> {
  return callBackend<InviteLink>(`/api/users/${userId}/invite-link`, { method: "POST" })
}
