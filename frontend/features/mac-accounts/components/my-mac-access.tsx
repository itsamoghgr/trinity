"use client"

import Link from "next/link"
import { LockIcon } from "lucide-react"

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

import { useMyMacAccess } from "../mac-account-hooks"
import { MacShellRow } from "./mac-shell-row"
import { RequestMacAccessCard } from "./request-mac-access-card"

function formatDate(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })
}

/** My own account on the Macs: how to log in to each one, or how to ask for access. */
export function MyMacAccess() {
  const { data: myAccess, isPending, error } = useMyMacAccess()

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  const username = myAccess.username
  if (!myAccess.has_access || !username) {
    return (
      <div className="flex max-w-2xl flex-col gap-6">
        {myAccess.account_status === "locked" && myAccess.files_deleted_after ? (
          <div className="flex gap-3 rounded-xl border bg-card p-4 text-sm">
            <LockIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
            <p>
              Your account <span className="font-mono">{username}</span> is locked: your access was taken
              away. Its files stay on the Macs until {formatDate(myAccess.files_deleted_after)}, then they are
              deleted. Ask an admin if you need them.
            </p>
          </div>
        ) : null}
        <RequestMacAccessCard latestRequest={myAccess.latest_request} />
      </div>
    )
  }

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-5">
        <CardTitle>
          Your account on the Macs: <span className="font-mono">{username}</span>
        </CardTitle>
        <CardDescription className="max-w-3xl">
          The same account on every Mac, with no admin rights. You log in with the SSH keys in{" "}
          <Link href="/settings/ssh-keys" className="font-medium text-foreground underline underline-offset-4">
            Settings › SSH keys
          </Link>
          ; passwords do not work. Memory on a Mac is shared with instances and models, and nothing reserves it
          for you: check what is free before a big job.
        </CardDescription>
      </CardHeader>
      {myAccess.macs.length === 0 ? (
        <p className="p-6 text-sm text-muted-foreground">No Mac has joined Trinity yet.</p>
      ) : (
        <ul className="divide-y">
          {myAccess.macs.map((mac) => (
            <MacShellRow key={mac.id} mac={mac} username={username} />
          ))}
        </ul>
      )}
    </Card>
  )
}
