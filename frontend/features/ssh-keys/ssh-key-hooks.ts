"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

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

export function useDeleteSshKey() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: deleteSshKey,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: sshKeyQueryKeys.mySshKeys }),
  })
}
