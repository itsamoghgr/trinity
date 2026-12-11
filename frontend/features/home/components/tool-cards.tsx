"use client"

import { useHasAnyPermission, useHasPermission } from "@/features/profile/profile-hooks"

import { ApiToolCard } from "./api-tool-card"
import { ChatToolCard } from "./chat-tool-card"
import { MacAccessToolCard } from "./mac-access-tool-card"
import { ModelsToolCard } from "./models-tool-card"

/** The other parts of Trinity, each only for people who may use it (so nobody's page asks for what it may not).
 * Two to a row; the rows share out whatever height the column has, so the cards line up with the side column. */
export function ToolCards() {
  const canUseModels = useHasPermission("language_models.use")
  const canSeeModels = useHasAnyPermission(["language_models.use", "language_models.add", "language_models.manage"])
  return (
    <div className="grid flex-1 auto-rows-fr gap-6 sm:grid-cols-2">
      {canUseModels ? <ChatToolCard /> : null}
      {canSeeModels ? <ModelsToolCard /> : null}
      {canUseModels ? <ApiToolCard /> : null}
      <MacAccessToolCard />
    </div>
  )
}
