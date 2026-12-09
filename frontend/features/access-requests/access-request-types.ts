/** Shapes from the backend's access_requests module (backend/app/modules/access_requests/schemas.py). */

export type AccessRequestStatus = "pending" | "approved" | "rejected"

export type AccessRequest = {
  id: string
  email: string
  full_name: string
  reason: string
  status: AccessRequestStatus
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  created_user_id: string | null
  created_at: string
}

export type AccessRequestCreateRequest = {
  email: string
  full_name: string
  reason: string
}

/** The reviewer copies invite_link to the person; it lets them set their password once. */
export type AccessRequestApproval = {
  access_request: AccessRequest
  user: { id: string; email: string; full_name: string; role_name: string }
  invite_link: string
}
