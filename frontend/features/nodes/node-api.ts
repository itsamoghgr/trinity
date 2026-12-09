import { callBackend } from "@/lib/api-client"

import type { Node, NodeJoinCode, NodeRegistration, NodeSettings, NodeUpdateRequest } from "./node-types"

export function fetchNodes(): Promise<Node[]> {
  return callBackend<Node[]>("/api/nodes")
}

export function registerNode(settings: NodeSettings): Promise<NodeRegistration> {
  return callBackend<NodeRegistration>("/api/nodes", { method: "POST", body: settings })
}

export function removeNode(nodeId: string): Promise<void> {
  return callBackend<void>(`/api/nodes/${nodeId}`, { method: "DELETE" })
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
