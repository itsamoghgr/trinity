"use client"

import Link from "next/link"

import { Skeleton } from "@/components/ui/skeleton"
import { formatTokenCount, useUsage } from "@/features/inference/inference-hooks"
import type { UsageTotals } from "@/features/inference/inference-types"
import { useHasAnyPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

const CHART_WIDTH = 300
const CHART_HEIGHT = 64
const GAP_BETWEEN_BARS = 2

function tokensOf(totals: UsageTotals): number {
  return totals.prompt_tokens + totals.completion_tokens
}

/** The last days_covered days, oldest first, as "YYYY-MM-DD" in UTC (the backend counts days in UTC). */
function lastDays(daysCovered: number): string[] {
  const today = new Date()
  return Array.from({ length: daysCovered }, (_, index) => {
    const day = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate()))
    day.setUTCDate(day.getUTCDate() - (daysCovered - 1 - index))
    return day.toISOString().slice(0, 10)
  })
}

function describeDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, { day: "numeric", month: "short", timeZone: "UTC" })
}

/** Only for people who may use, add or manage the models: the data behind it is theirs to see. */
export function TokenUsageCard() {
  const canSeeModels = useHasAnyPermission(["language_models.use", "language_models.add", "language_models.manage"])
  return canSeeModels ? <TokenUsageCardContent /> : null
}

/** My tokens of the last 30 days: the total, today, and one bar per day. */
function TokenUsageCardContent() {
  const { data: usage, error } = useUsage("mine")

  if (error) {
    return <p className="rounded-3xl bg-card p-5 text-sm text-destructive glass-surface">{error.message}</p>
  }
  if (!usage) {
    return <Skeleton className="h-56 w-full rounded-3xl" />
  }

  const days = lastDays(usage.days_covered)
  const tokensByDay = new Map(usage.by_day.map((entry) => [entry.day, entry]))
  const dailyTokens = days.map((day) => {
    const entry = tokensByDay.get(day)
    return { day, tokens: entry ? tokensOf(entry) : 0, requests: entry?.requests ?? 0 }
  })
  const today = dailyTokens.at(-1)!
  const busiestDay = Math.max(1, ...dailyTokens.map((entry) => entry.tokens))
  const barWidth = (CHART_WIDTH - GAP_BETWEEN_BARS * (days.length - 1)) / days.length
  const total = tokensOf(usage.totals)

  return (
    <section className="flex h-full flex-col gap-4 rounded-3xl bg-card p-5 glass-surface">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">Your tokens</h2>
        <Link href="/developer/usage" className="text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
          Last {usage.days_covered} days
        </Link>
      </div>
      <div className="flex items-baseline gap-2">
        <span className="text-4xl leading-none font-semibold tracking-[-0.04em] tabular-nums">
          {formatTokenCount(total)}
        </span>
        <span className="text-sm text-muted-foreground tabular-nums">
          in {usage.totals.requests} {usage.totals.requests === 1 ? "request" : "requests"}
        </span>
      </div>
      <svg
        viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
        preserveAspectRatio="none"
        className="h-16 w-full"
        role="img"
        aria-label={`Tokens per day over the last ${usage.days_covered} days; the busiest day had ${formatTokenCount(busiestDay)}.`}
      >
        {dailyTokens.map((entry, index) => {
          const height = entry.tokens === 0 ? 2 : Math.max(3, (entry.tokens / busiestDay) * CHART_HEIGHT)
          return (
            <rect
              key={entry.day}
              x={index * (barWidth + GAP_BETWEEN_BARS)}
              y={CHART_HEIGHT - height}
              width={barWidth}
              height={height}
              rx={1.5}
              className={cn(
                entry.tokens === 0 ? "fill-muted" : index === dailyTokens.length - 1 ? "fill-primary" : "fill-primary/45"
              )}
            >
              <title>
                {describeDay(entry.day)}: {entry.tokens.toLocaleString()} tokens, {entry.requests}{" "}
                {entry.requests === 1 ? "request" : "requests"}
              </title>
            </rect>
          )
        })}
      </svg>
      <p className="mt-auto text-xs text-muted-foreground tabular-nums">
        {total === 0 ? (
          <>
            Nothing yet.{" "}
            <Link href="/chat" className="font-medium text-primary underline-offset-4 hover:underline">
              Start a chat
            </Link>{" "}
            or use an API key.
          </>
        ) : (
          <>
            Today <span className="font-medium text-foreground">{today.tokens.toLocaleString()}</span> tokens in{" "}
            {today.requests} {today.requests === 1 ? "request" : "requests"}
          </>
        )}
      </p>
    </section>
  )
}
