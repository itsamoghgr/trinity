import { GettingStartedChecklist } from "@/features/home/components/getting-started-checklist"
import { Greeting } from "@/features/home/components/greeting"
import { MacsLivePanel } from "@/features/home/components/macs-live-panel"
import { ModelsInMemoryCard } from "@/features/home/components/models-in-memory-card"
import { QuickLinksRow } from "@/features/home/components/quick-links-row"
import { RunningInstances } from "@/features/home/components/running-instances"
import { TokenUsageCard } from "@/features/home/components/token-usage-card"

/** The Macs live at the top, then my tokens, the models in memory and my instances side by side, then a thin
 * row of ways into the rest. The model parts show only for people who may use the models; the row of cards
 * fits however many are left. */
export default function HomePage() {
  return (
    <>
      <Greeting />
      <GettingStartedChecklist />
      <MacsLivePanel />
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,19rem),1fr))] gap-6">
        <TokenUsageCard />
        <ModelsInMemoryCard />
        <RunningInstances />
      </div>
      <QuickLinksRow />
    </>
  )
}
