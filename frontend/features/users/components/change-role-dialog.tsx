"use client"

import { useState } from "react"
import { toast } from "sonner"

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

import { useChangeUserRole } from "../user-hooks"
import type { User } from "../user-types"

type ChangeRoleDialogProps = {
  user: User
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function ChangeRoleDialog({ user, open, onOpenChange }: ChangeRoleDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        {/* Mounted only while open, so it starts from the user's current role every time. */}
        {open ? <ChangeRoleForm user={user} onDone={() => onOpenChange(false)} /> : null}
      </DialogContent>
    </Dialog>
  )
}

function ChangeRoleForm({ user, onDone }: { user: User; onDone: () => void }) {
  const { data: roles = [] } = useRoles()
  const changeUserRole = useChangeUserRole()
  const [roleId, setRoleId] = useState(user.role_id)

  const chosenRole = roles.find((role) => role.id === roleId)

  function submitRole(event: React.FormEvent) {
    event.preventDefault()
    changeUserRole.mutate(
      { userId: user.id, roleId },
      {
        onSuccess: (updatedUser) => {
          toast.success(`${updatedUser.full_name} is now ${updatedUser.role_name}.`)
          onDone()
        },
      }
    )
  }

  return (
    <form onSubmit={submitRole} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>Change role</DialogTitle>
        <DialogDescription>
          The role decides what {user.full_name} may do and how much they may use.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-2">
        <Label htmlFor="change-role">Role</Label>
        <Select value={roleId} onValueChange={setRoleId}>
          <SelectTrigger id="change-role" className="w-full">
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
        {chosenRole?.description ? (
          <p className="text-xs text-muted-foreground">{chosenRole.description}</p>
        ) : null}
      </div>

      {changeUserRole.error ? (
        <p role="alert" className="text-sm text-destructive">
          {changeUserRole.error.message}
        </p>
      ) : null}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={roleId === user.role_id || changeUserRole.isPending}>
          {changeUserRole.isPending ? "Saving…" : "Save role"}
        </Button>
      </DialogFooter>
    </form>
  )
}
