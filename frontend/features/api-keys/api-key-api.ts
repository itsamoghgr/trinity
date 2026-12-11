import { callBackend } from "@/lib/api-client"

import type { ApiKey, ApiKeyCreateRequest, CreatedApiKey } from "./api-key-types"

export function fetchMyApiKeys(): Promise<ApiKey[]> {
  return callBackend<ApiKey[]>("/api/api-keys")
}

/** Everyone's keys; needs language_models.manage. */
export function fetchAllApiKeys(): Promise<ApiKey[]> {
  return callBackend<ApiKey[]>("/api/api-keys/all")
}

export function createApiKey(request: ApiKeyCreateRequest): Promise<CreatedApiKey> {
  return callBackend<CreatedApiKey>("/api/api-keys", { method: "POST", body: request })
}

export function revokeApiKey(apiKeyId: string): Promise<void> {
  return callBackend<void>(`/api/api-keys/${apiKeyId}`, { method: "DELETE" })
}
