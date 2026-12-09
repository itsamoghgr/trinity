import { getSupabaseClient } from "@/lib/supabase-client"

import type { AuthenticatorSetup, TwoFactorStatus } from "./security-types"

export async function changePassword(newPassword: string): Promise<void> {
  const { error } = await getSupabaseClient().auth.updateUser({ password: newPassword })
  if (error) {
    throw new Error(error.message)
  }
}

export async function fetchTwoFactorStatus(): Promise<TwoFactorStatus> {
  const { data, error } = await getSupabaseClient().auth.mfa.listFactors()
  if (error) {
    throw new Error(error.message)
  }
  const verifiedApp = data.totp.find((factor) => factor.status === "verified")
  return { isEnabled: verifiedApp !== undefined, factorId: verifiedApp?.id ?? null }
}

/** Starts setting up an authenticator app. Removes earlier set-ups that were never finished. */
export async function startAuthenticatorSetup(): Promise<AuthenticatorSetup> {
  const supabase = getSupabaseClient()
  const { data: factors } = await supabase.auth.mfa.listFactors()
  for (const unfinishedFactor of factors?.all.filter((factor) => factor.status === "unverified") ?? []) {
    await supabase.auth.mfa.unenroll({ factorId: unfinishedFactor.id })
  }
  const { data, error } = await supabase.auth.mfa.enroll({ factorType: "totp", issuer: "Trinity" })
  if (error) {
    throw new Error(error.message)
  }
  return { factorId: data.id, qrCodeImage: data.totp.qr_code, secret: data.totp.secret }
}

export async function confirmAuthenticatorSetup(factorId: string, code: string): Promise<void> {
  const { error } = await getSupabaseClient().auth.mfa.challengeAndVerify({ factorId, code })
  if (error) {
    throw new Error("That code is not right. Check the time on your phone and try the newest code.")
  }
}

export async function turnOffTwoFactor(factorId: string): Promise<void> {
  const { error } = await getSupabaseClient().auth.mfa.unenroll({ factorId })
  if (error) {
    throw new Error(error.message)
  }
}
