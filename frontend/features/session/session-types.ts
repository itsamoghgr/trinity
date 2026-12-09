export type SessionStatus = "loading" | "signed-in" | "signed-out"

export type SessionState = {
  status: SessionStatus
  email: string | null
}

export type SignInResult = {
  /** The person turned on two-factor authentication and still has to type a code. */
  needsSecondFactor: boolean
}
