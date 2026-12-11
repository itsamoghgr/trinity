"use client"

import { useState } from "react"
import { Trash2Icon, UserXIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { TableCell, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"

import { useDeleteMacAccountFiles, useTakeAwayMacAccess } from "../mac-account-hooks"
import type { MacAccount, MacAccountStatus } from "../mac-account-types"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const ACCOUNT_COLUMN_VISIBILITY = {
  macs: "hidden lg:table-cell",
  use: "hidden md:table-cell",
}

const STATUS_COLORS: Record<MacAccountStatus, string> = {
  active: "bg-running/12 text-running",
  locked: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  deleted: "bg-muted text-muted-foreground",
}

const STATUS_LABELS: Record<MacAccountStatus, string> = {
  active: "Active",
  locked: "Locked",
  deleted: "Deleted",
}

function formatDate(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
}

function formatMegabytes(megabytes: number): string {
  return megabytes >= 1024 ? `${(megabytes / 1024).toFixed(1)} GB` : `${megabytes} MB`
}

/** One person's account: how it stands on each Mac, what it takes there, and taking access away. */
export function MacAccountRow({ account }: { account: MacAccount }) {
  const [isTakeAwayOpen, setIsTakeAwayOpen] = useState(false)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const takeAwayAccess = useTakeAwayMacAccess()
  const deleteFiles = useDeleteMacAccountFiles()
  const memoryInMegabytes = account.on_macs.reduce((total, onMac) => total + onMac.memory_in_megabytes, 0)
  const diskInMegabytes = account.on_macs.reduce((total, onMac) => total + (onMac.disk_in_megabytes ?? 0), 0)
  const problems = account.on_macs.filter((onMac) => onMac.problem)

  function confirmTakeAway() {
    takeAwayAccess.mutate(account.id, {
      onSuccess: () => toast.success(`${account.full_name} can no longer log in. The account is locked within a minute.`),
      onError: (error) => toast.error(error.message),
    })
  }

  function confirmDeleteFiles() {
    deleteFiles.mutate(account.id, {
      onSuccess: () => toast.success(`${account.username} is deleted on every Mac within a minute, files and all.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow>
      <TableCell className="pl-4">
        <span className="font-mono font-medium">{account.username}</span>
        <span className="block text-xs text-muted-foreground">
          {account.full_name}, {account.email}
        </span>
      </TableCell>
      <TableCell>
        <Badge variant="secondary" className={cn(STATUS_COLORS[account.status])}>
          <span aria-hidden className="size-1.5 rounded-full bg-current" />
          {STATUS_LABELS[account.status]}
        </Badge>
        {account.status === "locked" && account.files_deleted_after ? (
          <span className="block pt-1 text-xs text-muted-foreground">
            Files deleted {formatDate(account.files_deleted_after)}
          </span>
        ) : null}
      </TableCell>
      <TableCell className={`${ACCOUNT_COLUMN_VISIBILITY.macs} text-sm text-muted-foreground`}>
        {account.on_macs.length === 0 ? (
          account.status === "deleted" ? "—" : "Not made yet"
        ) : (
          <span className="whitespace-normal">
            {account.on_macs.map((onMac) => `${onMac.node_name}${onMac.state === "active" ? "" : ` (${onMac.state})`}`).join(", ")}
          </span>
        )}
        {problems.map((onMac) => (
          <span key={onMac.node_id} className="block pt-1 text-xs whitespace-normal text-destructive">
            {onMac.node_name}: {onMac.problem}
          </span>
        ))}
      </TableCell>
      <TableCell className={`${ACCOUNT_COLUMN_VISIBILITY.use} text-sm text-muted-foreground tabular-nums`}>
        {account.on_macs.length === 0 ? (
          "—"
        ) : (
          <>
            <span className="block">{formatMegabytes(memoryInMegabytes)} memory now</span>
            <span className="block text-xs">{formatMegabytes(diskInMegabytes)} files</span>
          </>
        )}
      </TableCell>
      <TableCell className="pr-4 text-right">
        {account.status === "active" ? (
          <Button size="sm" variant="outline" disabled={takeAwayAccess.isPending} onClick={() => setIsTakeAwayOpen(true)}>
            <UserXIcon /> Take away access
          </Button>
        ) : account.status === "locked" ? (
          <Button size="sm" variant="outline" disabled={deleteFiles.isPending} onClick={() => setIsDeleteOpen(true)}>
            <Trash2Icon /> Delete now
          </Button>
        ) : null}
        <ConfirmDialog
          open={isTakeAwayOpen}
          onOpenChange={setIsTakeAwayOpen}
          title={`Take ${account.full_name}'s access away?`}
          description={`Their next ssh login is refused. Within a minute ${account.username} is locked on every Mac and everything it runs is stopped. Its files are kept for 30 days, then deleted. Giving access again brings the same account back.`}
          confirmLabel="Take away access"
          onConfirm={confirmTakeAway}
          isDestructive
        />
        <ConfirmDialog
          open={isDeleteOpen}
          onOpenChange={setIsDeleteOpen}
          title={`Delete ${account.username} now?`}
          description="The account and every file in its home folder are deleted on every Mac, instead of when the 30 days are up. This cannot be undone."
          confirmLabel="Delete account and files"
          onConfirm={confirmDeleteFiles}
          isDestructive
        />
      </TableCell>
    </TableRow>
  )
}
