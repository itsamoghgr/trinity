"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { fetchSystemSettings, updateSystemSettings } from "./system-settings-api"

const systemSettingsQueryKeys = {
  settings: ["system-settings"] as const,
}

export function useSystemSettings() {
  const session = useSession()
  return useQuery({
    queryKey: systemSettingsQueryKeys.settings,
    queryFn: fetchSystemSettings,
    enabled: session.status === "signed-in",
  })
}

export function useUpdateSystemSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: updateSystemSettings,
    onSuccess: (updatedSettings) => {
      queryClient.setQueryData(systemSettingsQueryKeys.settings, updatedSettings)
    },
  })
}
