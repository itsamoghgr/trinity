import type { Metadata } from "next"

import { RequirePermission } from "@/features/profile/components/require-permission"
import { HuggingFaceTokenForm } from "@/features/system-settings/components/hugging-face-token-form"
import { IdleUnloadSettingForm } from "@/features/system-settings/components/idle-unload-setting-form"

export const metadata: Metadata = { title: "System" }

export default function SystemSettingsPage() {
  return (
    <RequirePermission permissionKey="language_models.manage">
      <div className="flex flex-col gap-6">
        <IdleUnloadSettingForm />
        <HuggingFaceTokenForm />
      </div>
    </RequirePermission>
  )
}
