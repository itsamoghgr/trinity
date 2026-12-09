"use client"

import { useState } from "react"
import { UserPlusIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useRoles } from "@/features/roles/role-hooks"

import { useInviteUser } from "../user-hooks"
import type { InviteLink } from "../user-types"
import { InviteLinkDialog } from "./invite-link-dialog"

const EMAIL_ADDRESS_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const DEFAULT_ROLE_NAME = "employee"

/** Creates an account for a new person, then shows the link they use to set their password. */
export function InviteUserDialog() {
  const [open, setOpen] = useState(false)
  const [createdInviteLink, setCreatedInviteLink] = useState<InviteLink | null>(null)

  return (
    <>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogTrigger asChild>
          <Button>
            <UserPlusIcon /> Invite user
          </Button>
        </DialogTrigger>
        <DialogContent className="sm:max-w-md">
          {/* Mounted only while open, so the form starts fresh every time. */}
          {open ? (
            <InviteUserForm
              onCancel={() => setOpen(false)}
              onInvited={(inviteLink) => {
                setOpen(false)
                setCreatedInviteLink(inviteLink)
              }}
            />
          ) : null}
        </DialogContent>
      </Dialog>
      <InviteLinkDialog inviteLink={createdInviteLink} onClose={() => setCreatedInviteLink(null)} />
    </>
  )
}

type InviteUserFormProps = {
  onCancel: () => void
  onInvited: (inviteLink: InviteLink) => void
}

function InviteUserForm({ onCancel, onInvited }: InviteUserFormProps) {
  const { data: roles = [] } = useRoles()
  const inviteUser = useInviteUser()

  const [email, setEmail] = useState("")
  const [fullName, setFullName] = useState("")
  const [chosenRoleId, setChosenRoleId] = useState<string | undefined>(undefined)

  const defaultRole = roles.find((role) => role.name === DEFAULT_ROLE_NAME) ?? roles[0]
  const roleId = chosenRoleId ?? defaultRole?.id
  const isEmailValid = EMAIL_ADDRESS_PATTERN.test(email.trim())
  const canInvite = isEmailValid && fullName.trim() !== "" && roleId !== undefined && !inviteUser.isPending

  function submitInvite(event: React.FormEvent) {
    event.preventDefault()
    if (!roleId) {
      return
    }
    inviteUser.mutate(
      { email: email.trim(), full_name: fullName.trim(), role_id: roleId },
      { onSuccess: onInvited }
    )
  }

  return (
    <form onSubmit={submitInvite} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Invite user</DialogTitle>
        <DialogDescription>You get a link to send them. They set their own password with it.</DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-2">
        <Label htmlFor="invite-email">Email</Label>
        <Input
          id="invite-email"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          autoComplete="off"
          spellCheck={false}
          autoFocus
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="invite-full-name">Full name</Label>
        <Input
          id="invite-full-name"
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
          autoComplete="off"
          maxLength={200}
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="invite-role">Role</Label>
        <Select value={roleId} onValueChange={setChosenRoleId}>
          <SelectTrigger id="invite-role" className="w-full">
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

      {inviteUser.error ? (
        <p role="alert" className="text-sm text-destructive">
          {inviteUser.error.message}
        </p>
      ) : null}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={!canInvite}>
          {inviteUser.isPending ? "Inviting…" : "Invite"}
        </Button>
      </DialogFooter>
    </form>
  )
}
