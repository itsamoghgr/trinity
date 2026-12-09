import type { Metadata } from "next"

import { SetPasswordForm } from "@/features/session/components/set-password-form"

export const metadata: Metadata = { title: "Choose your password" }

export default function SetPasswordPage() {
  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/30 p-6">
      <SetPasswordForm />
    </main>
  )
}
