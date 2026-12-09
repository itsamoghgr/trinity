import type { Metadata } from "next"

import { ProfileForm } from "@/features/profile/components/profile-form"
import { QuotaCard } from "@/features/profile/components/quota-card"

export const metadata: Metadata = { title: "Profile" }

export default function ProfileSettingsPage() {
  return (
    <>
      <ProfileForm />
      <QuotaCard />
    </>
  )
}
