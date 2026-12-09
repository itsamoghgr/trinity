import { callBackend } from "@/lib/api-client"

import type {
  EffectivePermissions,
  InviteLink,
  PermissionOverride,
  QuotaOverrideValues,
  User,
  UserInviteRequest,
  UserQuota,
} from "./user-types"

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

export function fetchUserQuota(userId: string): Promise<UserQuota> {
  return callBackend<UserQuota>(`/api/users/${userId}/quota`)
}

export function replaceUserQuotaOverrides({
  userId,
  overrides,
}: {
  userId: string
  overrides: QuotaOverrideValues
}): Promise<UserQuota> {
  return callBackend<UserQuota>(`/api/users/${userId}/quota`, { method: "PUT", body: overrides })
}

export function fetchEffectivePermissions(userId: string): Promise<EffectivePermissions> {
  return callBackend<EffectivePermissions>(`/api/users/${userId}/effective-permissions`)
}

export function replacePermissionOverrides({
  userId,
  overrides,
}: {
  userId: string
  overrides: PermissionOverride[]
}): Promise<EffectivePermissions> {
  return callBackend<EffectivePermissions>(`/api/users/${userId}/permission-overrides`, {
    method: "PUT",
    body: { overrides },
  })
}
