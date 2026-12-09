"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { fetchMyProfile, fetchMyQuota, updateMyFullName } from "./profile-api"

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
