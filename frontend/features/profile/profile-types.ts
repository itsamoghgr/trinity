/** Shapes from the backend's users module (backend/app/modules/users/schemas.py). */

export type UserStatus = "invited" | "active" | "disabled"

/** Every permission that exists (backend/app/modules/roles/schemas.py, PermissionKey). */
export type PermissionKey =
  | "instances.create"
  | "instances.view_all"
  | "instances.manage_all"
  | "instance_images.manage"
  | "access_requests.review"
  | "users.view"
  | "users.manage"
  | "roles.manage"
  | "quotas.manage"
  | "nodes.view"
  | "nodes.manage"
  | "audit_logs.view"
  | "language_models.use"
  | "language_models.add"
  | "language_models.manage"
  | "mac_accounts.use"
  | "mac_accounts.manage"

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
  permission_keys: PermissionKey[]
}

/** Empty (null) means "no limit". */
export type QuotaValues = {
  maximum_instances: number | null
  maximum_cpu_cores: number | null
  maximum_memory_in_gigabytes: number | null
  maximum_disk_in_gigabytes: number | null
}

export type MyQuota = {
  effective: QuotaValues
  role_defaults: QuotaValues
}
