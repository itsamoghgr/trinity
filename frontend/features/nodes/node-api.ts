import { callBackend } from "@/lib/api-client"

import type { Node, NodeJoinCode, NodeRegistration, NodeSettings, NodeUpdateRequest } from "./node-types"

export function fetchNodes(): Promise<Node[]> {
  return callBackend<Node[]>("/api/nodes")
}

export function fetchNode(nodeId: string): Promise<Node> {
  return callBackend<Node>(`/api/nodes/${nodeId}`)
}

/** Restarts exo on the Mac. Every model loaded on it is unloaded. */
export function restartInferenceEngine(nodeId: string): Promise<Node> {
  return callBackend<Node>(`/api/nodes/${nodeId}/inference-engine/restart`, { method: "POST" })
}

export function registerNode(settings: NodeSettings): Promise<NodeRegistration> {
  return callBackend<NodeRegistration>("/api/nodes", { method: "POST", body: settings })
}

/** removeInstances: a Mac that stopped reporting for good goes together with its instances (marked deleted). */
export function removeNode({ nodeId, removeInstances }: { nodeId: string; removeInstances: boolean }): Promise<void> {
  return callBackend<void>(`/api/nodes/${nodeId}${removeInstances ? "?remove_instances=true" : ""}`, {
    method: "DELETE",
  })
}

export function updateNode({ nodeId, changes }: { nodeId: string; changes: NodeUpdateRequest }): Promise<Node> {
  return callBackend<Node>(`/api/nodes/${nodeId}`, { method: "PATCH", body: changes })
}

export function fetchJoinCode(): Promise<NodeJoinCode> {
  return callBackend<NodeJoinCode>("/api/nodes/join-code")
}

export function replaceJoinCode(): Promise<NodeJoinCode> {
  return callBackend<NodeJoinCode>("/api/nodes/join-code", { method: "POST" })
}
