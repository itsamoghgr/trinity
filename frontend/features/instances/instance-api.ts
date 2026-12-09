import { callBackend } from "@/lib/api-client"

import type { Instance, InstanceCreateRequest, InstanceImage, InstanceShare } from "./instance-types"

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

export function fetchInstance(instanceId: string): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}`)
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

/** Which of the owner's SSH keys may log in; a running instance gets them within seconds. */
export function changeInstanceSshKeys({
  instanceId,
  sshKeyIds,
}: {
  instanceId: string
  sshKeyIds: string[]
}): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}/ssh-keys`, {
    method: "PUT",
    body: { ssh_key_ids: sshKeyIds },
  })
}

/** Opens a TCP port in a bridged instance's firewall; a running instance changes within seconds. */
export function openInstancePort({
  instanceId,
  port,
  name,
}: {
  instanceId: string
  port: number
  name: string
}): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}/open-ports`, {
    method: "POST",
    body: { port, name: name.trim() === "" ? null : name.trim() },
  })
}

export function closeInstancePort({ instanceId, port }: { instanceId: string; port: number }): Promise<Instance> {
  return callBackend<Instance>(`/api/instances/${instanceId}/open-ports/${port}`, { method: "DELETE" })
}

export function fetchInstanceShares(instanceId: string): Promise<InstanceShare[]> {
  return callBackend<InstanceShare[]>(`/api/instances/${instanceId}/shares`)
}

export function shareInstance({ instanceId, email }: { instanceId: string; email: string }): Promise<InstanceShare> {
  return callBackend<InstanceShare>(`/api/instances/${instanceId}/shares`, { method: "POST", body: { email } })
}

/** The owner removes someone, or a person removes themselves. */
export function unshareInstance({ instanceId, userId }: { instanceId: string; userId: string }): Promise<void> {
  return callBackend<void>(`/api/instances/${instanceId}/shares/${userId}`, { method: "DELETE" })
}
