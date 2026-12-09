import type { Metadata } from "next"

import { SetPasswordForm } from "@/features/session/components/set-password-form"

export const metadata: Metadata = { title: "Choose your password" }

export default function SetPasswordPage() {
  return (
    <main className="flex min-h-svh animate-settle items-center justify-center p-6">
      <SetPasswordForm />
    </main>
  )
}
