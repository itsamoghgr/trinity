"use client"

import { useState } from "react"
import { ActivityIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { formatTokenCount, useUsage } from "../inference-hooks"
import type { Usage, UsageScope, UsageTotals } from "../inference-types"

/** Requests and tokens of the last 30 days. People with language_models.manage can switch to everyone's. */
export function UsageOverview() {
  const canSeeEveryone = useHasPermission("language_models.manage")
  const [scope, setScope] = useState<UsageScope>("mine")
  const { data: usage, isPending, error } = useUsage(scope)

  return (
    <div className="flex flex-col gap-6">
      {canSeeEveryone ? (
        <Tabs value={scope} onValueChange={(value) => setScope(value as UsageScope)}>
          <TabsList>
            <TabsTrigger value="mine">Mine</TabsTrigger>
            <TabsTrigger value="everyone">Everyone</TabsTrigger>
          </TabsList>
        </Tabs>
      ) : null}
      {isPending ? (
        <Skeleton className="h-72 w-full rounded-xl" />
      ) : error ? (
        <p className="text-sm text-destructive">{error.message}</p>
      ) : usage.totals.requests === 0 ? (
        <EmptyState
          icon={ActivityIcon}
          title="No requests in the last 30 days"
          description={
            scope === "mine"
              ? "Chats and programs using your API keys show up here."
              : "Nobody has used the language models in the last 30 days."
          }
        />
      ) : (
        <>
          <TokensPerDayCard usage={usage} />
          <BreakdownCard
            title="By model"
            rows={usage.by_model.map((row) => ({
              key: row.hugging_face_repository,
              name: row.hugging_face_repository,
              ...row,
            }))}
          />
          {scope === "everyone" ? (
            <BreakdownCard
              title="By person"
              rows={usage.by_person.map((row) => ({
                key: row.user_id ?? "removed",
                name: row.full_name ?? "Removed account",
                detail: row.email ?? undefined,
                ...row,
              }))}
            />
          ) : null}
        </>
      )}
    </div>
  )
}

type DayColumn = { day: string; tokens: number; requests: number }

/** Every day of the period, with days without requests as zero, oldest first. */
function fillDays(usage: Usage): DayColumn[] {
  const byDay = new Map(usage.by_day.map((row) => [row.day.slice(0, 10), row]))
  const columns: DayColumn[] = []
  const today = new Date()
  for (let daysAgo = usage.days_covered - 1; daysAgo >= 0; daysAgo--) {
    const date = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - daysAgo))
    const day = date.toISOString().slice(0, 10)
    const row = byDay.get(day)
    columns.push({
      day,
      tokens: row ? row.prompt_tokens + row.completion_tokens : 0,
      requests: row?.requests ?? 0,
    })
  }
  return columns
}

function formatDay(day: string, style: "short" | "long"): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
    ...(style === "long" ? { weekday: "short" } : {}),
  })
}

function TokensPerDayCard({ usage }: { usage: Usage }) {
  const columns = fillDays(usage)
  const highest = Math.max(...columns.map((column) => column.tokens), 1)
  const { totals } = usage

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>Tokens per day</CardTitle>
        <CardDescription>
          {formatTokenCount(totals.prompt_tokens + totals.completion_tokens)} tokens in{" "}
          {totals.requests.toLocaleString()} requests over the last {usage.days_covered} days:{" "}
          {formatTokenCount(totals.prompt_tokens)} sent, {formatTokenCount(totals.completion_tokens)} answered.
        </CardDescription>
      </CardHeader>
      <div className="px-6 pt-6 pb-4">
        <div className="relative">
          <span className="absolute -top-1 right-0 text-xs text-muted-foreground tabular-nums">
            {formatTokenCount(highest)}
          </span>
          <ol
            className="flex h-40 items-end gap-0.5 border-b border-border pt-5"
            aria-label="Tokens per day, oldest first"
          >
            {columns.map((column) => (
              <li key={column.day} className="group relative flex h-full flex-1 items-end">
                <div
                  className="w-full rounded-t-[4px] bg-primary/85 transition-colors group-hover:bg-primary"
                  style={{ height: column.tokens > 0 ? `max(2px, ${(column.tokens / highest) * 100}%)` : 0 }}
                />
                <span className="sr-only">
                  {formatDay(column.day, "long")}: {column.tokens} tokens in {column.requests} requests
                </span>
                <span
                  className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden -translate-x-1/2 rounded-md border bg-popover px-2 py-1 text-xs whitespace-nowrap text-popover-foreground shadow-sm group-hover:block"
                  aria-hidden
                >
                  <span className="font-medium">{formatDay(column.day, "long")}</span>
                  <br />
                  {column.tokens.toLocaleString()} tokens, {column.requests} requests
                </span>
              </li>
            ))}
          </ol>
        </div>
        <div className="mt-1.5 flex justify-between text-xs text-muted-foreground">
          <span>{formatDay(columns[0].day, "short")}</span>
          <span>Today</span>
        </div>
      </div>
    </Card>
  )
}

type BreakdownRow = UsageTotals & { key: string; name: string; detail?: string }

function BreakdownCard({ title, rows }: { title: string; rows: BreakdownRow[] }) {
  const highest = Math.max(...rows.map((row) => row.prompt_tokens + row.completion_tokens), 1)
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="pl-6">{title === "By model" ? "Model" : "Person"}</TableHead>
            <TableHead className="text-right">Requests</TableHead>
            <TableHead className="text-right">Sent</TableHead>
            <TableHead className="text-right">Answered</TableHead>
            <TableHead className="w-1/4 pr-6">Share of tokens</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => {
            const tokens = row.prompt_tokens + row.completion_tokens
            return (
              <TableRow key={row.key}>
                <TableCell className="max-w-72 pl-6">
                  <div className="truncate font-medium">{row.name}</div>
                  {row.detail ? <div className="truncate text-xs text-muted-foreground">{row.detail}</div> : null}
                </TableCell>
                <TableCell className="text-right tabular-nums">{row.requests.toLocaleString()}</TableCell>
                <TableCell className="text-right tabular-nums">{formatTokenCount(row.prompt_tokens)}</TableCell>
                <TableCell className="text-right tabular-nums">{formatTokenCount(row.completion_tokens)}</TableCell>
                <TableCell className="pr-6">
                  <div className="h-1.5 rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-primary/85"
                      style={{ width: `${(tokens / highest) * 100}%` }}
                    />
                  </div>
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </Card>
  )
}
