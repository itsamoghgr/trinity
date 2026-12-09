/** Shapes from the backend's users module (backend/app/modules/users/schemas.py), for managing other people. */

import type { UserStatus } from "@/features/profile/profile-types"

export type { UserStatus }

export type User = {
  id: string
  email: string
  full_name: string
  status: UserStatus
  role_id: string
  role_name: string
  invited_by_user_id: string | null
  disabled_at: string | null
  created_at: string
  updated_at: string
}

export type UserInviteRequest = {
  email: string
  full_name: string
  role_id: string
}

/** The admin copies invite_link to the person; it lets them set their password once. */
export type InviteLink = {
  user: User
  invite_link: string
}
