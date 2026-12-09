"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import {
  changeUserRole,
  disableUser,
  enableUser,
  fetchEffectivePermissions,
  fetchUserQuota,
  fetchUsers,
  generateNewInviteLink,
  inviteUser,
  replacePermissionOverrides,
  replaceUserQuotaOverrides,
} from "./user-api"
import type { InviteLink, User } from "./user-types"

const userQueryKeys = {
  allUsers: ["users", "all"] as const,
  quota: (userId: string) => ["users", userId, "quota"] as const,
  effectivePermissions: (userId: string) => ["users", userId, "effective-permissions"] as const,
}

/** Everyone with a Trinity account. Only loads for people allowed to see the list. */
export function useUsers() {
  const session = useSession()
  const canViewUsers = useHasPermission("users.view")
  return useQuery({
    queryKey: userQueryKeys.allUsers,
    queryFn: fetchUsers,
    enabled: session.status === "signed-in" && canViewUsers,
  })
}

/** Every action answers with the updated user: show it in the list straight away, then reload the list. */
function useShowUpdatedUser() {
  const queryClient = useQueryClient()
  return (updatedUser: User) => {
    queryClient.setQueryData<User[]>(userQueryKeys.allUsers, (currentUsers = []) => {
      const isNew = !currentUsers.some((user) => user.id === updatedUser.id)
      return isNew
        ? [...currentUsers, updatedUser]
        : currentUsers.map((user) => (user.id === updatedUser.id ? updatedUser : user))
    })
    return queryClient.invalidateQueries({ queryKey: userQueryKeys.allUsers })
  }
}

export function useInviteUser() {
  const showUpdatedUser = useShowUpdatedUser()
  return useMutation({
    mutationFn: inviteUser,
    onSuccess: (inviteLink: InviteLink) => showUpdatedUser(inviteLink.user),
  })
}

export function useChangeUserRole() {
  return useMutation({ mutationFn: changeUserRole, onSuccess: useShowUpdatedUser() })
}

export function useDisableUser() {
  return useMutation({ mutationFn: disableUser, onSuccess: useShowUpdatedUser() })
}

export function useEnableUser() {
  return useMutation({ mutationFn: enableUser, onSuccess: useShowUpdatedUser() })
}

export function useGenerateNewInviteLink() {
  return useMutation({ mutationFn: generateNewInviteLink })
}

/** One person's limits: what applies, the role's defaults and their own overrides. */
export function useUserQuota(userId: string) {
  const session = useSession()
  const canViewUsers = useHasPermission("users.view")
  return useQuery({
    queryKey: userQueryKeys.quota(userId),
    queryFn: () => fetchUserQuota(userId),
    enabled: session.status === "signed-in" && canViewUsers,
  })
}

export function useReplaceUserQuotaOverrides() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: replaceUserQuotaOverrides,
    onSuccess: (quota, { userId }) => queryClient.setQueryData(userQueryKeys.quota(userId), quota),
  })
}

/** One person's permissions: from their role, their own grants and denials, and the result. */
export function useEffectivePermissions(userId: string) {
  const session = useSession()
  const canViewUsers = useHasPermission("users.view")
  const canManageRoles = useHasPermission("roles.manage")
  return useQuery({
    queryKey: userQueryKeys.effectivePermissions(userId),
    queryFn: () => fetchEffectivePermissions(userId),
    enabled: session.status === "signed-in" && (canViewUsers || canManageRoles),
  })
}

export function useReplacePermissionOverrides() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: replacePermissionOverrides,
    onSuccess: (effectivePermissions, { userId }) =>
      queryClient.setQueryData(userQueryKeys.effectivePermissions(userId), effectivePermissions),
  })
}
