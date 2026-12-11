import type { Metadata } from "next"

import { ModelSpeedCard } from "@/features/inference/components/model-speed-card"
import { LanguageModelDetails } from "@/features/language-models/components/language-model-details"
import { RequirePermission } from "@/features/profile/components/require-permission"

export const metadata: Metadata = { title: "Model" }

export default async function ModelPage({ params }: PageProps<"/models/[modelId]">) {
  const { modelId } = await params
  return (
    <RequirePermission permissionKey={["language_models.use", "language_models.add", "language_models.manage"]}>
      <div className="flex flex-col gap-6">
        <LanguageModelDetails languageModelId={modelId} speedCard={<ModelSpeedCard languageModelId={modelId} />} />
      </div>
    </RequirePermission>
  )
}
