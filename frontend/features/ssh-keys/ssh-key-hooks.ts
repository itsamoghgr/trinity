"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useReloadInstances } from "@/features/instances/instance-hooks"
import { useSession } from "@/features/session/session-hooks"

import { addSshKey, deleteSshKey, fetchMySshKeys } from "./ssh-key-api"

const sshKeyQueryKeys = {
  mySshKeys: ["ssh-keys", "mine"] as const,
}

export function useMySshKeys() {
  const session = useSession()
  return useQuery({
    queryKey: sshKeyQueryKeys.mySshKeys,
    queryFn: fetchMySshKeys,
    enabled: session.status === "signed-in",
  })
}

export function useAddSshKey() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: addSshKey,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: sshKeyQueryKeys.mySshKeys }),
  })
}

/** Deleting a key also takes it out of my instances, so their keys are reloaded too. */
export function useDeleteSshKey() {
  const queryClient = useQueryClient()
  const reloadInstances = useReloadInstances()
  return useMutation({
    mutationFn: deleteSshKey,
    onSuccess: () =>
      Promise.all([queryClient.invalidateQueries({ queryKey: sshKeyQueryKeys.mySshKeys }), reloadInstances()]),
  })
}
