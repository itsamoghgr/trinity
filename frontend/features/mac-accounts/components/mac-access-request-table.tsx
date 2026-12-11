"use client"

import { useState } from "react"
import { InboxIcon } from "lucide-react"

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useUsers } from "@/features/users/user-hooks"

import { useMacAccessRequests } from "../mac-account-hooks"
import { MacAccessRequestRow, REQUEST_COLUMN_VISIBILITY } from "./mac-access-request-row"

type ListScope = "pending" | "decided"

/** People asking for an account on the Macs: waiting ones, and past decisions on a second tab. */
export function MacAccessRequestTable() {
  const { data: requests, isPending, error } = useMacAccessRequests()
  const { data: users = [] } = useUsers()
  const [listScope, setListScope] = useState<ListScope>("pending")

  if (isPending) {
    return <Skeleton className="h-40 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  const pendingRequests = requests.filter((request) => request.status === "pending")
  const decidedRequests = requests.filter((request) => request.status !== "pending")
  const shownRequests = listScope === "pending" ? pendingRequests : decidedRequests
  const userNames = new Map(users.map((user) => [user.id, user.full_name]))

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>Requests</CardTitle>
        <CardDescription>
          People ask on their Mac access page. Approving gives them mac_accounts.use; you can also give it to a
          role, or to one person under Users.
        </CardDescription>
      </CardHeader>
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
              <TableHead className={REQUEST_COLUMN_VISIBILITY.reason}>Reason</TableHead>
              <TableHead className={REQUEST_COLUMN_VISIBILITY.requested}>Asked</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="pr-4">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shownRequests.map((request) => (
              <MacAccessRequestRow
                key={request.id}
                request={request}
                reviewerName={request.reviewed_by_user_id ? userNames.get(request.reviewed_by_user_id) : undefined}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  )
}
