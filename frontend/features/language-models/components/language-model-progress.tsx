import { Progress } from "@/components/ui/progress"
import { cn } from "@/lib/utils"

type LanguageModelProgressProps = {
  /** What is happening, for example "Downloading" or "Loading layers". */
  label: string
  /** The figure on the right, for example "45%" or "12 of 36". */
  value?: string
  /** 0 to 100; null when nobody knows how far it is (the bar then only moves). */
  percentage: number | null
  /** Still working: a band of light runs over the bar. Off once it is done or has stopped. */
  isWorking?: boolean
  /** Shown under the bar, for example "1.2 of 2.1 GB". */
  detail?: string
  className?: string
}

/** A model coming to a Mac, or loading into memory: a label, a figure, and a thin bar. The same bar for
 * downloads, copies and loads, so everything that is still working looks alike. */
export function LanguageModelProgress({
  label,
  value,
  percentage,
  isWorking = true,
  detail,
  className,
}: LanguageModelProgressProps) {
  const accessibleLabel = value ? `${label}: ${value}` : label
  return (
    <div className={cn("flex min-w-0 flex-col gap-1", className)} aria-live="polite">
      <div className="flex items-baseline justify-between gap-3 text-xs">
        <span className="truncate text-muted-foreground">{label}</span>
        {value ? <span className="shrink-0 font-medium tabular-nums">{value}</span> : null}
      </div>
      {percentage === null ? (
        <div
          role="progressbar"
          aria-label={`${accessibleLabel}, still working`}
          className={cn("h-1.5 w-full rounded-full bg-primary/25", isWorking && "sheen")}
        />
      ) : (
        <Progress
          value={percentage}
          aria-label={accessibleLabel}
          className={cn(
            "h-1.5 bg-primary/15 [&>[data-slot=progress-indicator]]:transition-transform [&>[data-slot=progress-indicator]]:duration-700",
            isWorking && "[&>[data-slot=progress-indicator]]:sheen"
          )}
        />
      )}
      {detail ? <span className="text-xs text-muted-foreground tabular-nums">{detail}</span> : null}
    </div>
  )
}
