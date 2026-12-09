import { callBackend } from "@/lib/api-client"

import type { MyProfile, MyQuota } from "./profile-types"

export function fetchMyProfile(): Promise<MyProfile> {
  return callBackend<MyProfile>("/api/users/me")
}

export function updateMyFullName(fullName: string): Promise<MyProfile> {
  return callBackend<MyProfile>("/api/users/me", { method: "PATCH", body: { full_name: fullName } })
}

export function fetchMyQuota(): Promise<MyQuota> {
  return callBackend<MyQuota>("/api/users/me/quota")
}
