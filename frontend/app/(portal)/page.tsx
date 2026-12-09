import { GettingStartedChecklist } from "@/features/home/components/getting-started-checklist"
import { Greeting } from "@/features/home/components/greeting"
import { RunningInstances } from "@/features/home/components/running-instances"
import { UsageSummary } from "@/features/home/components/usage-summary"

export default function HomePage() {
  return (
    <>
      <Greeting />
      <GettingStartedChecklist />
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,24rem),1fr))] items-start gap-6">
        <RunningInstances />
        <UsageSummary />
      </div>
    </>
  )
}
