import { callBackend } from "@/lib/api-client"

import type { SshKey, SshKeyCreateRequest } from "./ssh-key-types"

export function fetchMySshKeys(): Promise<SshKey[]> {
  return callBackend<SshKey[]>("/api/ssh-keys")
}

export function addSshKey(request: SshKeyCreateRequest): Promise<SshKey> {
  return callBackend<SshKey>("/api/ssh-keys", { method: "POST", body: request })
}

export function deleteSshKey(keyId: string): Promise<void> {
  return callBackend<void>(`/api/ssh-keys/${keyId}`, { method: "DELETE" })
}
