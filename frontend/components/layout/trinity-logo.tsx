import { cn } from "@/lib/utils"

/** The three dots in Trinity red, from strong to faint: one for each Mac Studio. */
export const TRINITY_DOT_COLORS = ["var(--primary)", "color-mix(in srgb, var(--primary) 62%, transparent)", "color-mix(in srgb, var(--primary) 32%, transparent)"]

/** The logo: three dots in a row. Shown when the side bar is folded, and above the sign-in forms. */
export function TrinityDots({ size = "small" }: { size?: "small" | "large" }) {
  return (
    <span role="img" aria-label="Trinity" className={cn("flex", size === "large" ? "gap-1.5" : "gap-[3px]")}>
      {TRINITY_DOT_COLORS.map((color) => (
        <span
          key={color}
          className={cn("rounded-full", size === "large" ? "size-3.5" : "size-2")}
          style={{ backgroundColor: color, boxShadow: size === "large" ? `0 0 14px ${color}` : undefined }}
        />
      ))}
    </span>
  )
}

/** The name, spaced out with CSS so screen readers still read the word "Trinity". */
export function TrinityWordmark({ className }: { className?: string }) {
  return (
    <span className={cn("pl-[0.42em] font-semibold tracking-[0.42em] text-primary uppercase", className)}>Trinity</span>
  )
}
