"use client"

import { useState } from "react"

import { CopyButton } from "@/components/shared/copy-button"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useRoles } from "@/features/roles/role-hooks"

import { useApproveAccessRequest } from "../access-request-hooks"
import type { AccessRequest, AccessRequestApproval } from "../access-request-types"

const DEFAULT_ROLE_NAME = "employee"

type ApproveAccessRequestDialogProps = {
  accessRequest: AccessRequest
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** Choose a role, approve, then copy the invite link to send to the person. */
export function ApproveAccessRequestDialog({ accessRequest, open, onOpenChange }: ApproveAccessRequestDialogProps) {
  const [approval, setApproval] = useState<AccessRequestApproval | null>(null)

  function changeOpen(isOpen: boolean) {
    onOpenChange(isOpen)
    if (!isOpen) {
      setApproval(null)
    }
  }

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent className="sm:max-w-md">
        {approval ? (
          <InviteLinkView approval={approval} onDone={() => changeOpen(false)} />
        ) : open ? (
          <ApproveForm accessRequest={accessRequest} onCancel={() => changeOpen(false)} onApproved={setApproval} />
        ) : null}
      </DialogContent>
    </Dialog>
  )
}

type ApproveFormProps = {
  accessRequest: AccessRequest
  onCancel: () => void
  onApproved: (approval: AccessRequestApproval) => void
}

function ApproveForm({ accessRequest, onCancel, onApproved }: ApproveFormProps) {
  const { data: roles = [] } = useRoles()
  const approveAccessRequest = useApproveAccessRequest()
  const [chosenRoleId, setChosenRoleId] = useState<string | undefined>(undefined)

  const defaultRole = roles.find((role) => role.name === DEFAULT_ROLE_NAME) ?? roles[0]
  const roleId = chosenRoleId ?? defaultRole?.id

  function submitApproval(event: React.FormEvent) {
    event.preventDefault()
    if (!roleId) {
      return
    }
    approveAccessRequest.mutate({ accessRequestId: accessRequest.id, roleId }, { onSuccess: onApproved })
  }

  return (
    <form onSubmit={submitApproval} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Approve {accessRequest.full_name}?</DialogTitle>
        <DialogDescription>
          This creates an account for {accessRequest.email}. You get a link to send them.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-2">
        <Label htmlFor="approve-role">Role</Label>
        <Select value={roleId} onValueChange={setChosenRoleId}>
          <SelectTrigger id="approve-role" className="w-full">
            <SelectValue placeholder="Loading…" />
          </SelectTrigger>
          <SelectContent>
            {roles.map((role) => (
              <SelectItem key={role.id} value={role.id}>
                {role.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {approveAccessRequest.error ? (
        <p role="alert" className="text-sm text-destructive">
          {approveAccessRequest.error.message}
        </p>
      ) : null}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={roleId === undefined || approveAccessRequest.isPending}>
          {approveAccessRequest.isPending ? "Approving…" : "Approve"}
        </Button>
      </DialogFooter>
    </form>
  )
}

function InviteLinkView({ approval, onDone }: { approval: AccessRequestApproval; onDone: () => void }) {
  return (
    <div className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Link for {approval.user.full_name}</DialogTitle>
        <DialogDescription>
          Send this link to {approval.user.email}. It works once and lets them set their password. Trinity does not
          send it by email.
        </DialogDescription>
      </DialogHeader>
      <div className="flex items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
        <code className="min-w-0 flex-1 truncate font-mono text-xs" title={approval.invite_link}>
          {approval.invite_link}
        </code>
        <CopyButton text={approval.invite_link} label="link" />
      </div>
      <DialogFooter>
        <Button onClick={onDone}>Done</Button>
      </DialogFooter>
    </div>
  )
}
