import type { Metadata } from "next"

import { ApiKeyTable } from "@/features/api-keys/components/api-key-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "API keys" }

export default function ApiKeysSettingsPage() {
  return (
    <RequirePermission permissionKey="language_models.use">
      <ApiKeyTable />
    </RequirePermission>
  )
}
