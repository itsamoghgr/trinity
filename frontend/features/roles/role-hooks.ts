"use client"

import { useQuery } from "@tanstack/react-query"

import { useSession } from "@/features/session/session-hooks"

import { fetchRoles } from "./role-api"

const roleQueryKeys = {
  allRoles: ["roles"] as const,
}

/** Every role, for choosing one when inviting a user or changing their role. */
export function useRoles() {
  const session = useSession()
  return useQuery({
    queryKey: roleQueryKeys.allRoles,
    queryFn: fetchRoles,
    enabled: session.status === "signed-in",
    staleTime: 5 * 60 * 1000,
  })
}
