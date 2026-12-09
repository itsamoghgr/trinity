export type SessionStatus = "loading" | "signed-in" | "signed-out"

export type SessionState = {
  status: SessionStatus
  email: string | null
}

/** Whether Trinity still needs its first admin (backend: GET /api/users/first-admin). */
export type FirstAdminStatus = {
  is_needed: boolean
}

/** The setup page's form. setup_code comes from the link the install printed. */
export type FirstAdminRequest = {
  setup_code: string
  full_name: string
  email: string
  password: string
}

export type SignInResult = {
  /** The person turned on two-factor authentication and still has to type a code. */
  needsSecondFactor: boolean
}
