/** Shapes from the backend's mac_accounts module (backend/app/modules/mac_accounts/schemas.py). */

export type MacAccessRequestStatus = "pending" | "approved" | "rejected"

/** active: works on every Mac. locked: access taken away, files kept for now. deleted: files gone too. */
export type MacAccountStatus = "active" | "locked" | "deleted"

/** How an account stands on one Mac. missing: creating it there failed (the problem says why). */
export type AccountStateOnMac = "active" | "locked" | "missing"

export type MacAccessRequest = {
  id: string
  user_id: string
  full_name: string
  email: string
  reason: string
  status: MacAccessRequestStatus
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  created_at: string
}

export type MacForShell = {
  id: string
  name: string
  address: string
  is_online: boolean
  total_memory_in_gigabytes: number
  free_memory_in_gigabytes: number
  /** Empty (null) until the Mac has created the account. */
  account_state: AccountStateOnMac | null
  problem: string | null
}

export type MyMacAccess = {
  has_access: boolean
  username: string | null
  account_status: MacAccountStatus | null
  files_deleted_after: string | null
  macs: MacForShell[]
  latest_request: MacAccessRequest | null
}

export type MacAccountOnMac = {
  node_id: string
  node_name: string
  state: AccountStateOnMac
  memory_in_megabytes: number
  disk_in_megabytes: number | null
  problem: string | null
  reported_at: string
}

export type MacAccount = {
  id: string
  user_id: string
  full_name: string
  email: string
  username: string
  status: MacAccountStatus
  access_ended_at: string | null
  files_deleted_after: string | null
  created_at: string
  on_macs: MacAccountOnMac[]
}

export type MacAccountNodeStatus = {
  node_id: string
  node_name: string
  reported_at: string | null
  problem: string | null
}

export type MacAccountOverview = {
  accounts: MacAccount[]
  macs: MacAccountNodeStatus[]
}
