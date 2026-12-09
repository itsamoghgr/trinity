import type { Metadata } from "next"

import { ChangePasswordForm } from "@/features/security/components/change-password-form"
import { TwoFactorSettings } from "@/features/security/components/two-factor-settings"

export const metadata: Metadata = { title: "Security" }

export default function SecuritySettingsPage() {
  return (
    <>
      <ChangePasswordForm />
      <TwoFactorSettings />
    </>
  )
}
