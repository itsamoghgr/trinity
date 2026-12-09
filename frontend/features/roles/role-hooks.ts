"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import { createRole, deleteRole, fetchPermissions, fetchRoles, replaceRolePermissions, updateRole } from "./role-api"
import type { PermissionKey, RoleSettings } from "./role-types"

const roleQueryKeys = {
  allRoles: ["roles"] as const,
  allPermissions: ["permissions"] as const,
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

/** Every permission that exists, with its description. Only for people who manage roles. */
export function usePermissions() {
  const session = useSession()
  const canManageRoles = useHasPermission("roles.manage")
  return useQuery({
    queryKey: roleQueryKeys.allPermissions,
    queryFn: fetchPermissions,
    enabled: session.status === "signed-in" && canManageRoles,
    staleTime: Infinity,
  })
}

/** Role names show up on users too, so a change reloads both lists. */
function useReloadRolesAndUsers() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: roleQueryKeys.allRoles }),
      queryClient.invalidateQueries({ queryKey: ["users"] }),
    ])
}

export function useCreateRole() {
  return useMutation({ mutationFn: createRole, onSuccess: useReloadRolesAndUsers() })
}

/** Saves a role's settings and, when they changed, its permissions. */
export function useSaveRole() {
  const reloadRolesAndUsers = useReloadRolesAndUsers()
  return useMutation({
    mutationFn: async ({
      roleId,
      changes,
      permissionKeys,
    }: {
      roleId: string
      changes: Partial<RoleSettings>
      permissionKeys?: PermissionKey[]
    }) => {
      const updatedRole = await updateRole({ roleId, changes })
      return permissionKeys ? replaceRolePermissions({ roleId, permissionKeys }) : updatedRole
    },
    onSettled: reloadRolesAndUsers,
  })
}

export function useDeleteRole() {
  return useMutation({ mutationFn: deleteRole, onSuccess: useReloadRolesAndUsers() })
}
