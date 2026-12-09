import { Progress } from "@/components/ui/progress"
import { cn } from "@/lib/utils"

const NEARLY_FULL_PERCENTAGE = 80

type NodeCapacityProps = {
  label: string
  /** Given to instances on this Mac. */
  allocated: number
  /** What instances may use: the Mac's total minus what is kept free for macOS. */
  usable: number
  unit?: string
}

/** One compact bar for a table cell, for example "6 / 20 GB", red when nearly full. */
export function NodeCapacity({ label, allocated, usable, unit }: NodeCapacityProps) {
  const percentage = usable > 0 ? Math.min(100, Math.round((allocated / usable) * 100)) : 100
  const isNearlyFull = percentage >= NEARLY_FULL_PERCENTAGE
  const unitText = unit ? ` ${unit}` : ""

  return (
    <div className="flex w-28 flex-col gap-1">
      <span className={cn("text-xs text-muted-foreground tabular-nums", isNearlyFull && "text-destructive")}>
        {allocated} / {usable}
        {unitText}
      </span>
      <Progress
        value={percentage}
        aria-label={`${label}: ${allocated} of ${usable}${unitText} given to instances`}
        className={cn("h-1.5", isNearlyFull && "[&>[data-slot=progress-indicator]]:bg-destructive")}
      />
    </div>
  )
}
