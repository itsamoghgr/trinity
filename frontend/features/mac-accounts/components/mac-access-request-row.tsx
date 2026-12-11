"use client"

import { useState } from "react"
import { CheckIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { TableCell, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"

import { useApproveMacAccessRequest, useRejectMacAccessRequest } from "../mac-account-hooks"
import type { MacAccessRequest, MacAccessRequestStatus } from "../mac-account-types"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const REQUEST_COLUMN_VISIBILITY = {
  reason: "hidden lg:table-cell",
  requested: "hidden md:table-cell",
}

const STATUS_COLORS: Record<MacAccessRequestStatus, string> = {
  pending: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  approved: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  rejected: "bg-destructive/10 text-destructive",
}

const STATUS_LABELS: Record<MacAccessRequestStatus, string> = {
  pending: "Waiting",
  approved: "Approved",
  rejected: "Rejected",
}

function formatDate(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
}

type MacAccessRequestRowProps = {
  request: MacAccessRequest
  /** Who decided, when known. */
  reviewerName?: string
}

export function MacAccessRequestRow({ request, reviewerName }: MacAccessRequestRowProps) {
  const [isApproveOpen, setIsApproveOpen] = useState(false)
  const [isRejectOpen, setIsRejectOpen] = useState(false)
  const approveRequest = useApproveMacAccessRequest()
  const rejectRequest = useRejectMacAccessRequest()
  const isPending = request.status === "pending"
  const isDeciding = approveRequest.isPending || rejectRequest.isPending

  function confirmApprove() {
    approveRequest.mutate(request.id, {
      onSuccess: () => toast.success(`Approved. ${request.full_name}'s account appears on every Mac within a minute.`),
      onError: (error) => toast.error(error.message),
    })
  }

  function confirmReject() {
    rejectRequest.mutate(request.id, {
      onSuccess: () => toast.success(`Rejected the request from ${request.full_name}.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow>
      <TableCell className="pl-4">
        <span className="font-medium">{request.full_name}</span>
        <span className="block text-xs text-muted-foreground">{request.email}</span>
      </TableCell>
      <TableCell className={`${REQUEST_COLUMN_VISIBILITY.reason} max-w-md text-muted-foreground`}>
        <span className="line-clamp-2 whitespace-normal">{request.reason || "—"}</span>
      </TableCell>
      <TableCell className={`${REQUEST_COLUMN_VISIBILITY.requested} text-muted-foreground`}>
        {formatDate(request.created_at)}
      </TableCell>
      <TableCell>
        <Badge variant="secondary" className={cn(STATUS_COLORS[request.status])}>
          <span aria-hidden className="size-1.5 rounded-full bg-current" />
          {STATUS_LABELS[request.status]}
        </Badge>
        {!isPending && request.reviewed_at ? (
          <span className="block pt-1 text-xs text-muted-foreground">
            {reviewerName ? `by ${reviewerName}, ` : ""}
            {formatDate(request.reviewed_at)}
          </span>
        ) : null}
      </TableCell>
      <TableCell className="pr-4 text-right">
        {isPending ? (
          <div className="flex justify-end gap-2">
            <Button size="sm" variant="outline" disabled={isDeciding} onClick={() => setIsRejectOpen(true)}>
              <XIcon /> Reject
            </Button>
            <Button size="sm" disabled={isDeciding} onClick={() => setIsApproveOpen(true)}>
              <CheckIcon /> Approve
            </Button>
            <ConfirmDialog
              open={isApproveOpen}
              onOpenChange={setIsApproveOpen}
              title={`Give ${request.full_name} an account on the Macs?`}
              description="They get mac_accounts.use: their own macOS account on every Mac, with no admin rights, reached with ssh and their portal SSH keys. Their programs share each Mac's memory with instances and models."
              confirmLabel="Approve"
              onConfirm={confirmApprove}
            />
            <ConfirmDialog
              open={isRejectOpen}
              onOpenChange={setIsRejectOpen}
              title={`Reject ${request.full_name}?`}
              description="They see that it was turned down on their Mac access page, and can ask again."
              confirmLabel="Reject request"
              onConfirm={confirmReject}
              isDestructive
            />
          </div>
        ) : null}
      </TableCell>
    </TableRow>
  )
}
