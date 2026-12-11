import type { Metadata } from "next"

import { MemorySplitCard } from "@/features/inference/components/memory-split-card"
import { LanguageModelTable } from "@/features/language-models/components/language-model-table"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Models" }

export default function ModelsPage() {
  return (
    <RequirePermission permissionKey={["language_models.use", "language_models.add", "language_models.manage"]}>
      <div className="flex flex-col gap-6">
        <LanguageModelTable />
        <MemorySplitCard />
      </div>
    </RequirePermission>
  )
}
