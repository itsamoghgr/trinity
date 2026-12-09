import { cn } from "@/lib/utils"
import { TRINITY_DOT_COLORS } from "@/components/layout/trinity-logo"

/** Where each of the three dots sits in the triangle that turns. */
const DOT_PLACES = ["left-1/2 top-0 -translate-x-1/2", "bottom-[6%] left-0", "right-0 bottom-[6%]"]

type LoadingSpinnerProps = {
  /** small fits inside a button; large is for a whole page that is loading. */
  size?: "small" | "large"
  /** What is loading, for screen readers. Leave it out inside a button whose text already says it. */
  label?: string
  className?: string
}

/** The logo's three dots turning in a circle while something loads. */
export function LoadingSpinner({ size = "small", label, className }: LoadingSpinnerProps) {
  return (
    <span
      data-slot="loading-spinner"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={cn("relative inline-block shrink-0 animate-spinner-turn", size === "large" ? "size-10" : "size-4", className)}
    >
      {TRINITY_DOT_COLORS.map((color, index) => (
        <span
          key={color}
          className={cn("absolute rounded-full", DOT_PLACES[index], size === "large" ? "size-3" : "size-[5px]")}
          style={{ backgroundColor: color, boxShadow: size === "large" ? `0 0 12px ${color}` : undefined }}
        />
      ))}
    </span>
  )
}
