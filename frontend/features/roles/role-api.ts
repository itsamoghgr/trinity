import { callBackend } from "@/lib/api-client"

import type { Role } from "./role-types"

export function fetchRoles(): Promise<Role[]> {
  return callBackend<Role[]>("/api/roles")
}
