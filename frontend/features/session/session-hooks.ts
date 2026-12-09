"use client"

import { createContext, useContext } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useRouter } from "next/navigation"

import {
  createFirstAdmin,
  fetchFirstAdminStatus,
  needsSecondFactor,
  setNewPassword,
  signInWithPassword,
  signOut,
  verifySecondFactor,
} from "./session-api"
import type { FirstAdminRequest, SessionState } from "./session-types"

export const SessionContext = createContext<SessionState>({ status: "loading", email: null })

/** Who is logged in right now (filled in by SessionProvider). */
export function useSession(): SessionState {
  return useContext(SessionContext)
}

const firstAdminStatusQueryKey = ["first-admin-status"] as const

/** Whether Trinity still needs its first admin. Works without logging in. */
export function useFirstAdminStatus() {
  return useQuery({ queryKey: firstAdminStatusQueryKey, queryFn: fetchFirstAdminStatus })
}

export function useCreateFirstAdmin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: FirstAdminRequest) => createFirstAdmin(request),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: firstAdminStatusQueryKey }),
  })
}

export function useSignIn() {
  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      signInWithPassword(email, password),
  })
}

export function useVerifySecondFactor() {
  return useMutation({ mutationFn: (code: string) => verifySecondFactor(code) })
}

export function useNeedsSecondFactor() {
  return useMutation({ mutationFn: needsSecondFactor })
}

export function useSetNewPassword() {
  return useMutation({ mutationFn: (password: string) => setNewPassword(password) })
}

export function useSignOut() {
  const queryClient = useQueryClient()
  const router = useRouter()
  return useMutation({
    mutationFn: signOut,
    onSettled: () => {
      // Nothing from this person's session may stay on screen for the next one.
      queryClient.clear()
      router.replace("/login")
    },
  })
}
