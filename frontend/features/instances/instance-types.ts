/** Shapes from the backend's instances module (backend/app/modules/instances/schemas.py). */

export type InstanceStatus =
  | "pending"
  | "creating"
  | "starting"
  | "running"
  | "stopping"
  | "stopped"
  | "deleting"
  | "deleted"
  | "failed"

/** Statuses where a background job is still working, so the list must keep refreshing. */
export const CHANGING_STATUSES: readonly InstanceStatus[] = ["pending", "creating", "starting", "stopping", "deleting"]

/** The steps the Mac goes through to create an instance, in order (backend: VirtualMachineCreationStep). */
export const CREATION_STEPS = ["getting_image", "starting", "waiting_for_network", "adding_ssh_keys"] as const

export type CreationStep = (typeof CREATION_STEPS)[number]

export type InstanceImage = {
  id: string
  name: string
  default_username: string
  minimum_disk_in_gigabytes: number
}

export type Instance = {
  id: string
  name: string
  owner_user_id: string
  node_name: string | null
  image_name: string
  cpu_cores: number
  memory_in_gigabytes: number
  disk_in_gigabytes: number
  status: InstanceStatus
  ip_address: string | null
  ssh_command: string | null
  failure_message: string | null
  /** While creating: the current step, and the base image download percentage when it is known. */
  creation_step: CreationStep | null
  download_percent: number | null
  status_changed_at: string
  expires_at: string | null
  last_started_at: string | null
  last_stopped_at: string | null
  created_at: string
  updated_at: string
}

export type InstanceSize = {
  cpu_cores: number
  memory_in_gigabytes: number
  disk_in_gigabytes: number
}

export type InstanceCreateRequest = InstanceSize & {
  name: string
  image_id: string
}

/** What this person's instances use together, next to the most they may use. Empty (null) means no limit. */
export type InstanceUsage = {
  used: { instances: number } & InstanceSize
  maximum: {
    instances: number | null
    cpu_cores: number | null
    memory_in_gigabytes: number | null
    disk_in_gigabytes: number | null
  }
}
