import { Progress } from "@/components/ui/progress"
import { cn } from "@/lib/utils"

const NEARLY_FULL_PERCENTAGE = 80

type UsageBarProps = {
  label: string
  used: number
  /** Empty (null) means no limit: only the amount used is shown. */
  maximum: number | null
  /** Shown after the numbers, for example "GB". Leave empty for counts like instances. */
  unit?: string
}

/** "CPU cores — 6 of 8 used", with a bar that turns red when nearly full. Without a limit there is no bar. */
export function UsageBar({ label, used, maximum, unit }: UsageBarProps) {
  const unitText = unit ? ` ${unit}` : ""

  if (maximum === null) {
    return (
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-muted-foreground tabular-nums">
          {used}
          {unitText} used · no limit
        </span>
      </div>
    )
  }

  const percentage = maximum > 0 ? Math.min(100, Math.round((used / maximum) * 100)) : 100
  const isNearlyFull = percentage >= NEARLY_FULL_PERCENTAGE

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className={cn("text-muted-foreground tabular-nums", isNearlyFull && "text-destructive")}>
          {used}
          {unitText} of {maximum}
          {unitText}
        </span>
      </div>
      <Progress
        value={percentage}
        aria-label={`${label}: ${used} of ${maximum}${unitText} used`}
        className={cn(isNearlyFull && "[&>[data-slot=progress-indicator]]:bg-destructive")}
      />
    </div>
  )
}
