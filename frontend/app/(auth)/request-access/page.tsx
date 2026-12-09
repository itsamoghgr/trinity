import type { Metadata } from "next"

import { RequestAccessForm } from "@/features/access-requests/components/request-access-form"

export const metadata: Metadata = { title: "Request access" }

export default function RequestAccessPage() {
  return (
    <main className="flex min-h-svh animate-settle items-center justify-center p-6">
      <RequestAccessForm />
    </main>
  )
}
