"use client"

import { useState } from "react"
import { BanIcon, CircleCheckIcon, EllipsisIcon, LinkIcon, SlidersHorizontalIcon, UserCogIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { TableCell, TableRow } from "@/components/ui/table"
import { useHasPermission, useMyProfile } from "@/features/profile/profile-hooks"

import { useDisableUser, useEnableUser, useGenerateNewInviteLink } from "../user-hooks"
import type { InviteLink, User } from "../user-types"
import { ChangeRoleDialog } from "./change-role-dialog"
import { InviteLinkDialog } from "./invite-link-dialog"
import { UserDetailsSheet } from "./user-details-sheet"
import { UserStatusBadge } from "./user-status-badge"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  email: "hidden md:table-cell",
  joined: "hidden lg:table-cell",
}

function formatDate(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
}

export function UserRow({ user }: { user: User }) {
  const { data: myProfile } = useMyProfile()
  const canManageUsers = useHasPermission("users.manage")
  const [isDetailsOpen, setIsDetailsOpen] = useState(false)
  const [isChangeRoleOpen, setIsChangeRoleOpen] = useState(false)
  const [isDisableOpen, setIsDisableOpen] = useState(false)
  const [newInviteLink, setNewInviteLink] = useState<InviteLink | null>(null)
  const disableUser = useDisableUser()
  const enableUser = useEnableUser()
  const generateNewInviteLink = useGenerateNewInviteLink()

  const isMe = user.id === myProfile?.id
  const isDisabled = user.status === "disabled"
  // An invited person gets a fresh invite; an active one gets a link to set a new password.
  const linkActionLabel = user.status === "invited" ? "New invite link" : "Password reset link"

  function confirmDisable() {
    disableUser.mutate(user.id, {
      onSuccess: () => toast.success(`${user.full_name} is disabled and can no longer log in.`),
      onError: (error) => toast.error(error.message),
    })
  }

  function enable() {
    enableUser.mutate(user.id, {
      onSuccess: () => toast.success(`${user.full_name} can log in again.`),
      onError: (error) => toast.error(error.message),
    })
  }

  function createLink() {
    generateNewInviteLink.mutate(user.id, {
      onSuccess: setNewInviteLink,
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow>
      <TableCell className="pl-4">
        <span className="font-medium">{user.full_name}</span>
        {isMe ? <span className="ml-2 text-xs text-muted-foreground">(you)</span> : null}
        {/* On narrow screens the email column is hidden, so show it under the name. */}
        <span className="block text-xs text-muted-foreground md:hidden">{user.email}</span>
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.email} text-muted-foreground`}>{user.email}</TableCell>
      <TableCell>{user.role_name}</TableCell>
      <TableCell>
        <UserStatusBadge status={user.status} />
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.joined} text-muted-foreground`}>
        {formatDate(user.created_at)}
      </TableCell>
      <TableCell className="w-10 pr-4 text-right">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${user.full_name}`}>
              <EllipsisIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => setIsDetailsOpen(true)}>
              <SlidersHorizontalIcon /> Limits and permissions
            </DropdownMenuItem>
            {canManageUsers ? (
              <>
                <DropdownMenuItem disabled={isDisabled} onClick={() => setIsChangeRoleOpen(true)}>
                  <UserCogIcon /> Change role
                </DropdownMenuItem>
                <DropdownMenuItem disabled={isDisabled || generateNewInviteLink.isPending} onClick={createLink}>
                  <LinkIcon /> {linkActionLabel}
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                {isDisabled ? (
                  <DropdownMenuItem disabled={enableUser.isPending} onClick={enable}>
                    <CircleCheckIcon /> Enable
                  </DropdownMenuItem>
                ) : (
                  <DropdownMenuItem variant="destructive" disabled={isMe} onClick={() => setIsDisableOpen(true)}>
                    <BanIcon /> Disable
                  </DropdownMenuItem>
                )}
              </>
            ) : null}
          </DropdownMenuContent>
        </DropdownMenu>
        <UserDetailsSheet user={user} open={isDetailsOpen} onOpenChange={setIsDetailsOpen} />
        {canManageUsers ? (
          <>
            <ChangeRoleDialog user={user} open={isChangeRoleOpen} onOpenChange={setIsChangeRoleOpen} />
            <ConfirmDialog
              open={isDisableOpen}
              onOpenChange={setIsDisableOpen}
              title={`Disable ${user.full_name}?`}
              description="They are logged out and can no longer log in. Their instances and data stay. You can enable them again later."
              confirmLabel="Disable user"
              onConfirm={confirmDisable}
              isDestructive
            />
            <InviteLinkDialog inviteLink={newInviteLink} onClose={() => setNewInviteLink(null)} />
          </>
        ) : null}
      </TableCell>
    </TableRow>
  )
}
