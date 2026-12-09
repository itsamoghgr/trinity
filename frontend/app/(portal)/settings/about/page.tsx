import type { Metadata } from "next"

import { MacVersionsCard } from "@/features/releases/components/mac-versions-card"
import { VersionCard } from "@/features/releases/components/version-card"
import { WhatsNewCard } from "@/features/releases/components/whats-new-card"

export const metadata: Metadata = { title: "About" }

export default function AboutSettingsPage() {
  return (
    <>
      <VersionCard />
      <WhatsNewCard />
      <MacVersionsCard />
    </>
  )
}
