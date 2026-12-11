"use client"

import { TerminalSquareIcon, TriangleAlertIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"

import { useMacAccountOverview } from "../mac-account-hooks"
import { ACCOUNT_COLUMN_VISIBILITY, MacAccountRow } from "./mac-account-row"

/** Everyone's account on the Macs, and any Mac that cannot handle accounts. */
export function MacAccountTable() {
  const { data: overview, isPending, error } = useMacAccountOverview()

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  const macsWithProblems = overview.macs.filter((mac) => mac.problem)

  return (
    <div className="flex flex-col gap-4">
      {macsWithProblems.map((mac) => (
        <div key={mac.node_id} className="flex gap-3 rounded-xl border border-destructive/30 bg-card p-4 text-sm">
          <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-destructive" />
          <p>
            <span className="font-medium">{mac.node_name}:</span> {mac.problem}
          </p>
        </div>
      ))}
      {overview.accounts.length === 0 ? (
        <EmptyState
          icon={TerminalSquareIcon}
          title="No accounts on the Macs yet"
          description="Everyone with mac_accounts.use gets one, made by the Macs themselves within a minute."
        />
      ) : (
        <Card className="gap-0 py-0">
          <CardHeader className="border-b py-4">
            <CardTitle>Accounts</CardTitle>
            <CardDescription>
              One per person, the same on every Mac. Memory is what their programs take right now; nothing reserves
              it for them.
            </CardDescription>
          </CardHeader>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-4">Account</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className={ACCOUNT_COLUMN_VISIBILITY.macs}>On the Macs</TableHead>
                <TableHead className={ACCOUNT_COLUMN_VISIBILITY.use}>Using</TableHead>
                <TableHead className="pr-4">
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {overview.accounts.map((account) => (
                <MacAccountRow key={account.id} account={account} />
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  )
}
