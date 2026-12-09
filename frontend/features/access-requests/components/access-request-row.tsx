"use client"

import { useState } from "react"
import { CheckIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { TableCell, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"

import { useRejectAccessRequest } from "../access-request-hooks"
import type { AccessRequest, AccessRequestStatus } from "../access-request-types"
import { ApproveAccessRequestDialog } from "./approve-access-request-dialog"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  reason: "hidden lg:table-cell",
  requested: "hidden md:table-cell",
}

const STATUS_COLORS: Record<AccessRequestStatus, string> = {
  pending: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  approved: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  rejected: "bg-destructive/10 text-destructive",
}

const STATUS_LABELS: Record<AccessRequestStatus, string> = {
  pending: "Waiting",
  approved: "Approved",
  rejected: "Rejected",
}

function formatDate(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
}

type AccessRequestRowProps = {
  accessRequest: AccessRequest
  /** Who decided, when known. */
  reviewerName?: string
}

export function AccessRequestRow({ accessRequest, reviewerName }: AccessRequestRowProps) {
  const [isApproveOpen, setIsApproveOpen] = useState(false)
  const [isRejectOpen, setIsRejectOpen] = useState(false)
  const rejectAccessRequest = useRejectAccessRequest()
  const isPending = accessRequest.status === "pending"

  function confirmReject() {
    rejectAccessRequest.mutate(accessRequest.id, {
      onSuccess: () => toast.success(`Rejected the request from ${accessRequest.full_name}.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow>
      <TableCell className="pl-4">
        <span className="font-medium">{accessRequest.full_name}</span>
        <span className="block text-xs text-muted-foreground">{accessRequest.email}</span>
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.reason} max-w-md text-muted-foreground`}>
        <span className="line-clamp-2 whitespace-normal">{accessRequest.reason || "—"}</span>
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.requested} text-muted-foreground`}>
        {formatDate(accessRequest.created_at)}
      </TableCell>
      <TableCell>
        <Badge variant="secondary" className={cn(STATUS_COLORS[accessRequest.status])}>
          <span aria-hidden className="size-1.5 rounded-full bg-current" />
          {STATUS_LABELS[accessRequest.status]}
        </Badge>
        {!isPending && accessRequest.reviewed_at ? (
          <span className="block pt-1 text-xs text-muted-foreground">
            {reviewerName ? `by ${reviewerName}, ` : ""}
            {formatDate(accessRequest.reviewed_at)}
          </span>
        ) : null}
      </TableCell>
      <TableCell className="pr-4 text-right">
        {isPending ? (
          <div className="flex justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={rejectAccessRequest.isPending}
              onClick={() => setIsRejectOpen(true)}
            >
              <XIcon /> Reject
            </Button>
            <Button size="sm" onClick={() => setIsApproveOpen(true)}>
              <CheckIcon /> Approve
            </Button>
            <ApproveAccessRequestDialog
              accessRequest={accessRequest}
              open={isApproveOpen}
              onOpenChange={setIsApproveOpen}
            />
            <ConfirmDialog
              open={isRejectOpen}
              onOpenChange={setIsRejectOpen}
              title={`Reject ${accessRequest.full_name}?`}
              description="No account is created. Trinity does not tell them; let them know yourself if needed. They can ask again later."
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
