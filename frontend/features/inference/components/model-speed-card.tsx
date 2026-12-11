"use client"

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

import { formatDuration, formatTokenCount, formatTokensPerSecond, useModelSpeed } from "../inference-hooks"
import type { ModelSpeed, ModelSpeedTotals } from "../inference-types"

type DayColumn = { day: string; totals: ModelSpeedTotals | null }

/** How fast one model answers and how much it is used, everyone's requests over the last 30 days together:
 * the headline figures, then tokens per second for each day. */
export function ModelSpeedCard({ languageModelId }: { languageModelId: string }) {
  const { data: speed, error } = useModelSpeed(languageModelId)

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>Speed</CardTitle>
        <CardDescription>
          Everyone&rsquo;s requests over the last 30 days. Speed counts the answer&rsquo;s tokens after the first
          one; the time to the first token includes waiting for the model to load.
        </CardDescription>
      </CardHeader>
      {error ? (
        <p className="p-6 text-sm text-destructive">{error.message}</p>
      ) : !speed ? (
        <div className="p-6">
          <Skeleton className="h-40 w-full" />
        </div>
      ) : speed.totals.requests === 0 ? (
        <p className="p-6 text-sm text-muted-foreground">
          Nobody has asked this model anything in the last 30 days. Its speed shows after the first chat or API
          request.
        </p>
      ) : (
        <div className="flex flex-col gap-6 px-6 py-5">
          <SpeedFigures totals={speed.totals} />
          <SpeedPerDay speed={speed} />
        </div>
      )}
    </Card>
  )
}

function SpeedFigures({ totals }: { totals: ModelSpeedTotals }) {
  const figures = [
    {
      label: "Tokens per second",
      value: totals.tokens_per_second !== null ? formatTokensPerSecond(totals.tokens_per_second) : "Not measured",
    },
    {
      label: "Time to first token, typical",
      value:
        totals.median_time_to_first_token_in_milliseconds !== null
          ? formatDuration(totals.median_time_to_first_token_in_milliseconds)
          : "Not measured",
    },
    { label: "Requests", value: totals.requests.toLocaleString() },
    {
      label: "Tokens sent and answered",
      value: `${formatTokenCount(totals.prompt_tokens)} and ${formatTokenCount(totals.completion_tokens)}`,
    },
  ]
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
      {figures.map((figure) => (
        <div key={figure.label} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">{figure.label}</dt>
          <dd className="truncate text-xl font-semibold tracking-[-0.02em] tabular-nums">{figure.value}</dd>
        </div>
      ))}
    </dl>
  )
}

/** One column per day, oldest first, as tall as that day's tokens per second. Days without measured
 * answers stay empty. */
function SpeedPerDay({ speed }: { speed: ModelSpeed }) {
  const columns = fillDays(speed)
  const highest = Math.max(...columns.map((column) => column.totals?.tokens_per_second ?? 0), 1)

  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between text-xs text-muted-foreground">
        <span>Tokens per second, per day</span>
        <span className="tabular-nums">{formatTokensPerSecond(highest)}</span>
      </div>
      <ol className="flex h-28 items-end gap-0.5 border-b border-border" aria-label="Tokens per second per day, oldest first">
        {columns.map((column) => {
          const tokensPerSecond = column.totals?.tokens_per_second ?? null
          return (
            <li key={column.day} className="group relative flex h-full flex-1 items-end">
              <div
                className="w-full rounded-t-[4px] bg-primary/85 transition-colors group-hover:bg-primary"
                style={{ height: tokensPerSecond ? `max(2px, ${(tokensPerSecond / highest) * 100}%)` : 0 }}
              />
              <span className="sr-only">{describeDay(column)}</span>
              {column.totals ? (
                <span
                  className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden -translate-x-1/2 rounded-md border bg-popover px-2 py-1 text-xs whitespace-nowrap text-popover-foreground shadow-sm group-hover:block"
                  aria-hidden
                >
                  {describeDay(column)}
                </span>
              ) : null}
            </li>
          )
        })}
      </ol>
      <div className="mt-1.5 flex justify-between text-xs text-muted-foreground">
        <span>{formatDay(columns[0].day)}</span>
        <span>Today</span>
      </div>
    </div>
  )
}

function fillDays(speed: ModelSpeed): DayColumn[] {
  const byDay = new Map(speed.by_day.map((row) => [row.day.slice(0, 10), row]))
  const columns: DayColumn[] = []
  const today = new Date()
  for (let daysAgo = speed.days_covered - 1; daysAgo >= 0; daysAgo--) {
    const date = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - daysAgo))
    const day = date.toISOString().slice(0, 10)
    columns.push({ day, totals: byDay.get(day) ?? null })
  }
  return columns
}

function formatDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, { timeZone: "UTC", day: "numeric", month: "short" })
}

function describeDay(column: DayColumn): string {
  if (!column.totals) {
    return `${formatDay(column.day)}: no requests`
  }
  const requests = `${column.totals.requests} ${column.totals.requests === 1 ? "request" : "requests"}`
  return column.totals.tokens_per_second !== null
    ? `${formatDay(column.day)}: ${formatTokensPerSecond(column.totals.tokens_per_second)} tokens/s, ${requests}`
    : `${formatDay(column.day)}: ${requests}, speed not measured`
}
