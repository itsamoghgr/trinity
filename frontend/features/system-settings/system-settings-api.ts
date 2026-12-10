import { callBackend } from "@/lib/api-client"

import type { SystemSettings, SystemSettingsUpdate } from "./system-settings-types"

export function fetchSystemSettings(): Promise<SystemSettings> {
  return callBackend<SystemSettings>("/api/system-settings")
}

export function updateSystemSettings(changes: SystemSettingsUpdate): Promise<SystemSettings> {
  return callBackend<SystemSettings>("/api/system-settings", { method: "PATCH", body: changes })
}
