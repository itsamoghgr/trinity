import { callBackend } from "@/lib/api-client"

import type { Permission, PermissionKey, Role, RoleCreateRequest, RoleSettings } from "./role-types"

export function fetchRoles(): Promise<Role[]> {
  return callBackend<Role[]>("/api/roles")
}

export function fetchPermissions(): Promise<Permission[]> {
  return callBackend<Permission[]>("/api/permissions")
}

export function createRole(request: RoleCreateRequest): Promise<Role> {
  return callBackend<Role>("/api/roles", { method: "POST", body: request })
}

export function updateRole({ roleId, changes }: { roleId: string; changes: Partial<RoleSettings> }): Promise<Role> {
  return callBackend<Role>(`/api/roles/${roleId}`, { method: "PATCH", body: changes })
}

export function replaceRolePermissions({
  roleId,
  permissionKeys,
}: {
  roleId: string
  permissionKeys: PermissionKey[]
}): Promise<Role> {
  return callBackend<Role>(`/api/roles/${roleId}/permissions`, {
    method: "PUT",
    body: { permission_keys: permissionKeys },
  })
}

export function deleteRole(roleId: string): Promise<void> {
  return callBackend<void>(`/api/roles/${roleId}`, { method: "DELETE" })
}
