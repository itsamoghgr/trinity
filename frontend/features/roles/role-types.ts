/** Shapes from the backend's roles module (backend/app/modules/roles/schemas.py). */

import type { PermissionKey } from "@/features/profile/profile-types"

export type { PermissionKey }

/** The built-in admin role always has every permission. */
export const ADMIN_ROLE_NAME = "admin"

export type Permission = {
  key: PermissionKey
  description: string
}

/** What an admin fills in for a role. */
export type RoleSettings = {
  name: string
  description: string
  /** When true, people with this role have no limits unless they have their own; the numbers below are kept but not used. */
  has_no_limits: boolean
  default_maximum_instances: number
  default_maximum_cpu_cores: number
  default_maximum_memory_in_gigabytes: number
  default_maximum_disk_in_gigabytes: number
  /** Empty (null) means instances of this role never expire. */
  instance_lifetime_in_days: number | null
  deletion_grace_period_in_days: number
}

export type Role = RoleSettings & {
  id: string
  is_system_role: boolean
  permission_keys: PermissionKey[]
  created_at: string
  updated_at: string
}

export type RoleCreateRequest = RoleSettings & { permission_keys: PermissionKey[] }
