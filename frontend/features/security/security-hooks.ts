"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import {
  changePassword,
  confirmAuthenticatorSetup,
  fetchTwoFactorStatus,
  startAuthenticatorSetup,
  turnOffTwoFactor,
} from "./security-api"

const securityQueryKeys = {
  twoFactorStatus: ["security", "two-factor"] as const,
}

export function useChangePassword() {
  return useMutation({ mutationFn: changePassword })
}

export function useTwoFactorStatus() {
  const session = useSession()
  return useQuery({
    queryKey: securityQueryKeys.twoFactorStatus,
    queryFn: fetchTwoFactorStatus,
    enabled: session.status === "signed-in",
  })
}

export function useStartAuthenticatorSetup() {
  return useMutation({ mutationFn: startAuthenticatorSetup })
}

export function useConfirmAuthenticatorSetup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ factorId, code }: { factorId: string; code: string }) => confirmAuthenticatorSetup(factorId, code),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: securityQueryKeys.twoFactorStatus }),
  })
}

export function useTurnOffTwoFactor() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: turnOffTwoFactor,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: securityQueryKeys.twoFactorStatus }),
  })
}
