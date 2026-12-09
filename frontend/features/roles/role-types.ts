/** Shapes from the backend's roles module (backend/app/modules/roles/schemas.py). */

export type Role = {
  id: string
  name: string
  description: string
  is_system_role: boolean
  default_maximum_instances: number
  default_maximum_cpu_cores: number
  default_maximum_memory_in_gigabytes: number
  default_maximum_disk_in_gigabytes: number
  instance_lifetime_in_days: number | null
  deletion_grace_period_in_days: number
}
