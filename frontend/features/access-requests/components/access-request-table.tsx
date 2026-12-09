"use client"

import { useState } from "react"
import { InboxIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useUsers } from "@/features/users/user-hooks"

import { useAccessRequests } from "../access-request-hooks"
import { AccessRequestRow, COLUMN_VISIBILITY } from "./access-request-row"

type ListScope = "pending" | "decided"

/** Requests waiting for a decision, and past decisions on a second tab. */
export function AccessRequestTable() {
  const { data: accessRequests, isPending, error } = useAccessRequests()
  const { data: users = [] } = useUsers()
  const [listScope, setListScope] = useState<ListScope>("pending")

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }
  if (accessRequests.length === 0) {
    return (
      <EmptyState
        icon={InboxIcon}
        title="No access requests yet"
        description="People without an account can ask for one from the login page. Their requests show up here."
      />
    )
  }

  const pendingRequests = accessRequests.filter((accessRequest) => accessRequest.status === "pending")
  const decidedRequests = accessRequests.filter((accessRequest) => accessRequest.status !== "pending")
  const shownRequests = listScope === "pending" ? pendingRequests : decidedRequests
  const userNames = new Map(users.map((user) => [user.id, user.full_name]))

  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        <Tabs value={listScope} onValueChange={(value) => setListScope(value as ListScope)}>
          <TabsList>
            <TabsTrigger value="pending">Waiting ({pendingRequests.length})</TabsTrigger>
            <TabsTrigger value="decided">Decided ({decidedRequests.length})</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>
      {shownRequests.length === 0 ? (
        <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <InboxIcon className="size-6" />
          {listScope === "pending" ? "Nothing is waiting for a decision." : "No decisions yet."}
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">Person</TableHead>
              <TableHead className={COLUMN_VISIBILITY.reason}>Reason</TableHead>
              <TableHead className={COLUMN_VISIBILITY.requested}>Requested</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="pr-4">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shownRequests.map((accessRequest) => (
              <AccessRequestRow
                key={accessRequest.id}
                accessRequest={accessRequest}
                reviewerName={
                  accessRequest.reviewed_by_user_id ? userNames.get(accessRequest.reviewed_by_user_id) : undefined
                }
              />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  )
}
