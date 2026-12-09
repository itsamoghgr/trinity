"use client"

import { useState } from "react"
import { ScrollTextIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useUsers } from "@/features/users/user-hooks"

import { useAuditLog } from "../audit-log-hooks"
import type { AuditLogFilters as AuditLogFilterValues } from "../audit-log-types"
import { AuditLogFilters } from "./audit-log-filters"
import { AuditLogRow, COLUMN_VISIBILITY } from "./audit-log-row"

/** Who did what and when, newest first, with filters and a "Show older" button. */
export function AuditLogTable() {
  const [filters, setFilters] = useState<AuditLogFilterValues>({})
  const auditLog = useAuditLog(filters)
  const { data: users = [] } = useUsers()

  const entries = auditLog.data?.pages.flatMap((page) => page.entries) ?? []
  const userNames = new Map(users.map((user) => [user.id, user.full_name]))

  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        <AuditLogFilters filters={filters} onChange={setFilters} />
      </div>
      {auditLog.isPending ? (
        <Skeleton className="m-4 h-48 rounded-lg" />
      ) : auditLog.error ? (
        <p className="p-4 text-sm text-destructive">{auditLog.error.message}</p>
      ) : entries.length === 0 ? (
        <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <ScrollTextIcon className="size-6" />
          Nothing recorded yet{filters.targetType || filters.actorUserId ? " for these filters" : ""}.
        </div>
      ) : (
        <>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-36 pl-4">When</TableHead>
                <TableHead>What happened</TableHead>
                <TableHead className={`${COLUMN_VISIBILITY.details} pr-4`}>Details</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {entries.map((entry) => (
                <AuditLogRow
                  key={entry.id}
                  entry={entry}
                  actorName={entry.actor_user_id ? userNames.get(entry.actor_user_id) : undefined}
                />
              ))}
            </TableBody>
          </Table>
          {auditLog.hasNextPage ? (
            <div className="flex justify-center border-t p-3">
              <Button
                variant="outline"
                size="sm"
                disabled={auditLog.isFetchingNextPage}
                onClick={() => auditLog.fetchNextPage()}
              >
                {auditLog.isFetchingNextPage ? "Loading…" : "Show older"}
              </Button>
            </div>
          ) : null}
        </>
      )}
    </Card>
  )
}
