/** Shapes from the backend's nodes module (backend/app/modules/nodes/schemas.py). */

export type NodeStatus = "online" | "offline" | "maintenance"

export type Node = {
  id: string
  name: string
  agent_url: string
  public_address: string
  status: NodeStatus
  /** How its instances are reached: their own network address (bridged), or through the Mac (private). */
  instance_network: "private" | "bridged"
  total_cpu_cores: number
  total_memory_in_gigabytes: number
  total_disk_in_gigabytes: number
  reserved_cpu_cores: number
  reserved_memory_in_gigabytes: number
  reserved_disk_in_gigabytes: number
  allocated_cpu_cores: number
  allocated_memory_in_gigabytes: number
  allocated_disk_in_gigabytes: number
  free_cpu_cores: number
  free_memory_in_gigabytes: number
  free_disk_in_gigabytes: number
  agent_version: string | null
  last_heartbeat_at: string | null
  created_at: string
}

/** What an admin fills in for a Mac. The reserved amounts are kept free for macOS itself. */
export type NodeSettings = {
  name: string
  agent_url: string
  public_address: string
  reserved_cpu_cores: number
  reserved_memory_in_gigabytes: number
  reserved_disk_in_gigabytes: number
}

/** Only the fields that are sent are changed. Status can only be set to "maintenance" or back to "online". */
export type NodeUpdateRequest = Partial<NodeSettings> & { status?: "online" | "maintenance" }

/** The code setup-mac.sh node asks for, so a Mac adds itself. Only admins see it. */
export type NodeJoinCode = {
  code: string
  created_at: string
}

/** agent_token is shown only once: it goes into the node-agent's settings on that Mac. */
export type NodeRegistration = {
  node: Node
  agent_token: string
}
