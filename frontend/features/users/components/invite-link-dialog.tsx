"use client"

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

import type { InviteLink } from "../user-types"

type InviteLinkDialogProps = {
  /** The link to show; the dialog is open while there is one. */
  inviteLink: InviteLink | null
  onClose: () => void
}

/** Shows a one-time link for the admin to send to the person, for example in chat or email. */
export function InviteLinkDialog({ inviteLink, onClose }: InviteLinkDialogProps) {
  return (
    <Dialog open={inviteLink !== null} onOpenChange={(isOpen) => (isOpen ? null : onClose())}>
      <DialogContent className="sm:max-w-lg">
        {inviteLink ? (
          <>
            <DialogHeader>
              <DialogTitle>Link for {inviteLink.user.full_name}</DialogTitle>
              <DialogDescription>
                Send this link to {inviteLink.user.email}. It works once and lets them set their password. Trinity
                does not send it by email.
              </DialogDescription>
            </DialogHeader>
            <div className="flex items-center gap-1 rounded-lg bg-muted/60 py-0.5 pr-0.5 pl-3">
              <code className="min-w-0 flex-1 truncate font-mono text-xs" title={inviteLink.invite_link}>
                {inviteLink.invite_link}
              </code>
              <CopyButton text={inviteLink.invite_link} label="link" />
            </div>
            <DialogFooter>
              <Button onClick={onClose}>Done</Button>
            </DialogFooter>
          </>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
