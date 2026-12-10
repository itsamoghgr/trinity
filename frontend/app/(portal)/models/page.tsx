import type { Metadata } from "next"

import { LanguageModelTable } from "@/features/language-models/components/language-model-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Models" }

export default function ModelsPage() {
  return (
    <RequirePermission permissionKey={["language_models.use", "language_models.add", "language_models.manage"]}>
      <LanguageModelTable />
    </RequirePermission>
  )
}
