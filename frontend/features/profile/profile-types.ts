/** Shapes from the backend's users module (backend/app/modules/users/schemas.py). */

export type UserStatus = "invited" | "active" | "disabled"

export type MyProfile = {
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
  permission_keys: string[]
}

export type QuotaValues = {
  maximum_instances: number
  maximum_cpu_cores: number
  maximum_memory_in_gigabytes: number
  maximum_disk_in_gigabytes: number
}

export type MyQuota = {
  effective: QuotaValues
  role_defaults: QuotaValues
}
