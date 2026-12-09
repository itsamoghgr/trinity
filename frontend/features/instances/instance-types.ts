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

/** One of the owner's SSH keys that may log in (backend: InstanceSshKeyResponse). */
export type InstanceSshKey = {
  id: string
  name: string
  fingerprint: string
}

/** A TCP port opened in a bridged instance's firewall (backend: InstanceOpenPortResponse). ssh (22) is never listed. */
export type InstanceOpenPort = {
  port: number
  /** What runs there, for example "web app". */
  name: string | null
  created_at: string
}

export type Instance = {
  id: string
  name: string
  owner_user_id: string
  owner_full_name: string
  /** The owner shared it with me: I can log in, but not change it. */
  is_shared_with_me: boolean
  /** How many people the owner shared it with. */
  shared_with_count: number
  /** The owner's keys that may log in. People it is shared with use all of their own keys. */
  ssh_keys: InstanceSshKey[]
  node_name: string | null
  /** bridged: it has its own address on the office network; private: only inside its Mac. Empty once the Mac is removed. */
  instance_network: "bridged" | "private" | null
  /** Ports others on the network may reach, besides ssh (22). Only on a bridged Mac. */
  open_ports: InstanceOpenPort[]
  image_name: string
  cpu_cores: number
  memory_in_gigabytes: number
  disk_in_gigabytes: number
  status: InstanceStatus
  ip_address: string | null
  /** Only while running. On a private Mac it works only on that Mac itself (see instance_network). */
  ssh_command: string | null
  /** The login user, for the ~/.ssh/config entry and copying files. Only while running. */
  ssh_username: string | null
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

/** A co-worker the owner shared an instance with (backend: InstanceShareResponse). */
export type InstanceShare = {
  user_id: string
  full_name: string
  email: string
  created_at: string
}

export type InstanceSize = {
  cpu_cores: number
  memory_in_gigabytes: number
  disk_in_gigabytes: number
}

export type InstanceCreateRequest = InstanceSize & {
  name: string
  image_id: string
  /** Which of my SSH keys may log in. Left out: all of them. */
  ssh_key_ids?: string[]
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
