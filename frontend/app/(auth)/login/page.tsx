import { Suspense } from "react"
import type { Metadata } from "next"

import { LoginForm } from "@/features/session/components/login-form"

export const metadata: Metadata = { title: "Log in" }

export default function LoginPage() {
  return (
    <main className="flex min-h-svh animate-settle items-center justify-center p-6">
      {/* The form reads ?next= from the address, which needs a Suspense boundary. */}
      <Suspense>
        <LoginForm />
      </Suspense>
    </main>
  )
}
