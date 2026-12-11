import { GettingStartedChecklist } from "@/features/home/components/getting-started-checklist"
import { Greeting } from "@/features/home/components/greeting"
import { RunningInstances } from "@/features/home/components/running-instances"
import { ToolCards } from "@/features/home/components/tool-cards"
import { UsageSummary } from "@/features/home/components/usage-summary"

/** Two columns on wide screens: instances and the tool cards on the left, stretched to the height of the
 * side column (getting started, usage) on the right, so neither leaves an empty gap. One column on narrow ones. */
export default function HomePage() {
  return (
    <>
      <Greeting />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <RunningInstances />
          <ToolCards />
        </div>
        <div className="flex flex-col gap-6">
          <GettingStartedChecklist />
          <UsageSummary />
        </div>
      </div>
    </>
  )
}
