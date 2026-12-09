import type { Metadata } from "next"

import { FirstAdminForm } from "@/features/session/components/first-admin-form"

export const metadata: Metadata = { title: "Set up Trinity" }

type SetupPageProps = {
  searchParams: Promise<{ code?: string | string[] }>
}

export default async function SetupPage({ searchParams }: SetupPageProps) {
  const { code } = await searchParams
  return (
    <main className="flex min-h-svh animate-settle items-center justify-center p-6">
      <FirstAdminForm setupCode={typeof code === "string" ? code : ""} />
    </main>
  )
}
