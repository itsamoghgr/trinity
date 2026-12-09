import { getSupabaseClient } from "@/lib/supabase-client"

import type { SessionState, SignInResult } from "./session-types"

/** Supabase Auth's English messages, rewritten in plain words where they are unclear. */
function toReadableMessage(message: string): string {
  if (message.toLowerCase().includes("invalid login credentials")) {
    return "Email or password is wrong."
  }
  if (message.toLowerCase().includes("banned")) {
    return "Your account is disabled. Contact an admin."
  }
  return message
}

export async function readCurrentSession(): Promise<SessionState> {
  const { data } = await getSupabaseClient().auth.getSession()
  return data.session
    ? { status: "signed-in", email: data.session.user.email ?? null }
    : { status: "signed-out", email: null }
}

/** Calls onChange whenever the person logs in or out. Returns a function that stops listening. */
export function listenToSessionChanges(onChange: (session: SessionState) => void): () => void {
  const { data } = getSupabaseClient().auth.onAuthStateChange((_event, session) => {
    onChange(
      session
        ? { status: "signed-in", email: session.user.email ?? null }
        : { status: "signed-out", email: null }
    )
  })
  return () => data.subscription.unsubscribe()
}

export async function needsSecondFactor(): Promise<boolean> {
  const { data } = await getSupabaseClient().auth.mfa.getAuthenticatorAssuranceLevel()
  return data?.nextLevel === "aal2" && data.currentLevel !== "aal2"
}

export async function signInWithPassword(email: string, password: string): Promise<SignInResult> {
  const { error } = await getSupabaseClient().auth.signInWithPassword({ email, password })
  if (error) {
    throw new Error(toReadableMessage(error.message))
  }
  return { needsSecondFactor: await needsSecondFactor() }
}

export async function verifySecondFactor(code: string): Promise<void> {
  const supabase = getSupabaseClient()
  const { data: factors, error: listError } = await supabase.auth.mfa.listFactors()
  if (listError) {
    throw new Error(toReadableMessage(listError.message))
  }
  const authenticatorApp = factors.totp.find((factor) => factor.status === "verified")
  if (!authenticatorApp) {
    throw new Error("No authenticator app is set up for this account.")
  }
  const { error } = await supabase.auth.mfa.challengeAndVerify({ factorId: authenticatorApp.id, code })
  if (error) {
    throw new Error("That code is not right. Check the time on your phone and try the newest code.")
  }
}

export async function setNewPassword(password: string): Promise<void> {
  const { error } = await getSupabaseClient().auth.updateUser({ password })
  if (error) {
    throw new Error(toReadableMessage(error.message))
  }
}

export async function signOut(): Promise<void> {
  await getSupabaseClient().auth.signOut()
}
