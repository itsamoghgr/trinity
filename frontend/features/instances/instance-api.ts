import { callBackend } from "@/lib/api-client"

import type { Instance, InstanceCreateRequest, InstanceImage } from "./instance-types"

export function fetchInstanceImages(): Promise<InstanceImage[]> {
  return callBackend<InstanceImage[]>("/api/instance-images")
}

export function fetchMyInstances(): Promise<Instance[]> {
  return callBackend<Instance[]>("/api/instances")
}

/** Everyone's instances; the backend allows it only with instances.view_all. */
export function fetchEveryonesInstances(): Promise<Instance[]> {
  return callBackend<Instance[]>("/api/instances?everyone=true")
}

export function createInstance(request: InstanceCreateRequest): Promise<Instance> {
  return callBackend<Instance>("/api/instances", { method: "POST", body: request })
}

export function startInstance(instanceId: string): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}/start`, { method: "POST" })
}

export function stopInstance(instanceId: string): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}/stop`, { method: "POST" })
}

export function deleteInstance(instanceId: string): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}`, { method: "DELETE" })
}
