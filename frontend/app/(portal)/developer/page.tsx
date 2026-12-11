import type { Metadata } from "next"

import { GetStartedCard } from "@/features/api-keys/components/get-started-card"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "API" }

export default function DeveloperPage() {
  return (
    <RequirePermission permissionKey="language_models.use">
      <GetStartedCard />
    </RequirePermission>
  )
}
