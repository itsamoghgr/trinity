import type { Metadata } from "next"

import { UsageOverview } from "@/features/inference/components/usage-overview"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Usage" }

export default function UsagePage() {
  return (
    <RequirePermission permissionKey={["language_models.use", "language_models.manage"]}>
      <UsageOverview />
    </RequirePermission>
  )
}
