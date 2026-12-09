/** Shapes from the backend's users module (backend/app/modules/users/schemas.py), for managing other people. */

import type { PermissionKey, QuotaValues, UserStatus } from "@/features/profile/profile-types"

export type { PermissionKey, QuotaValues, UserStatus }

export type User = {
  id: string
  email: string
  full_name: string
  status: UserStatus
  role_id: string
  role_name: string
  invited_by_user_id: string | null
  disabled_at: string | null
  created_at: string
  updated_at: string
}

export type UserInviteRequest = {
  email: string
  full_name: string
  role_id: string
}

/** The admin copies invite_link to the person; it lets them set their password once. */
export type InviteLink = {
  user: User
  invite_link: string
}

/** has_no_limits switches every limit off for this person. Otherwise empty (null) means "use the role's default". */
export type QuotaOverrideValues = {
  has_no_limits: boolean
  maximum_instances: number | null
  maximum_cpu_cores: number | null
  maximum_memory_in_gigabytes: number | null
  maximum_disk_in_gigabytes: number | null
}

/** effective is what applies; role_defaults is all empty (null) when the role has no limits. */
export type UserQuota = {
  effective: QuotaValues
  role_defaults: QuotaValues
  overrides: QuotaOverrideValues
}

export type PermissionOverrideEffect = "grant" | "deny"

export type PermissionOverride = {
  permission_key: PermissionKey
  effect: PermissionOverrideEffect
}

export type EffectivePermissions = {
  role_permission_keys: PermissionKey[]
  overrides: PermissionOverride[]
  effective_permission_keys: PermissionKey[]
}
