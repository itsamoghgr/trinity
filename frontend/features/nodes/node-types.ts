/** Shapes from the backend's nodes module (backend/app/modules/nodes/schemas.py). */

export type NodeStatus = "online" | "offline" | "maintenance"

/** How exo, which runs language models, is doing on a Mac (backend: InferenceEngineState). */
export type InferenceEngineState = "not_installed" | "off" | "starting" | "running" | "failed"

/** exo on a Mac, as its node-agent last reported. state is null until it reports. */
export type InferenceEngineStatus = {
  state: InferenceEngineState | null
  version: string | null
  problem: string | null
  /** exo's own id for the Mac. */
  exo_node_id: string | null
}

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
  /** Switched in the portal; the Mac's node-agent starts or stops exo to match within 30 seconds. */
  runs_language_models: boolean
  inference_engine: InferenceEngineStatus
  /** Memory held by loaded language models; free_memory_in_gigabytes already leaves it out. */
  language_model_memory_in_gigabytes: number
  /** Where the other Macs copy models from over Thunderbolt; null without cables. */
  thunderbolt_address: string | null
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
export type NodeUpdateRequest = Partial<NodeSettings> & {
  status?: "online" | "maintenance"
  runs_language_models?: boolean
}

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
