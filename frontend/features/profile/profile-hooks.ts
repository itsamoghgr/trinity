"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { fetchMyProfile, fetchMyQuota, updateMyFullName } from "./profile-api"
import type { PermissionKey } from "./profile-types"

const profileQueryKeys = {
  myProfile: ["profile", "me"] as const,
  myQuota: ["profile", "me", "quota"] as const,
}

export function useMyProfile() {
  const session = useSession()
  return useQuery({
    queryKey: profileQueryKeys.myProfile,
    queryFn: fetchMyProfile,
    enabled: session.status === "signed-in",
  })
}

/**
 * Whether I may do something, for showing or hiding pages and buttons.
 * Only for a tidy screen: the backend checks every request again.
 */
export function useHasPermission(permissionKey: PermissionKey): boolean {
  const { data: profile } = useMyProfile()
  return profile?.permission_keys.includes(permissionKey) ?? false
}

/** Whether I have at least one of the permissions. Like useHasPermission, only for a tidy screen. */
export function useHasAnyPermission(permissionKeys: PermissionKey[]): boolean {
  const { data: profile } = useMyProfile()
  return permissionKeys.some((permissionKey) => profile?.permission_keys.includes(permissionKey) ?? false)
}

export function useMyQuota() {
  const session = useSession()
  return useQuery({
    queryKey: profileQueryKeys.myQuota,
    queryFn: fetchMyQuota,
    enabled: session.status === "signed-in",
  })
}

export function useUpdateMyFullName() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: updateMyFullName,
    onSuccess: (updatedProfile) => {
      queryClient.setQueryData(profileQueryKeys.myProfile, updatedProfile)
    },
  })
}
