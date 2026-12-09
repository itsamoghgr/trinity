"use client"

import { Separator } from "@/components/ui/separator"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"

import type { User } from "../user-types"
import { UserPermissionOverrides } from "./user-permission-overrides"
import { UserQuotaForm } from "./user-quota-form"
import { UserStatusBadge } from "./user-status-badge"

type UserDetailsSheetProps = {
  user: User
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** A side panel with one person's own limits and permissions, on top of what their role gives. */
export function UserDetailsSheet({ user, open, onOpenChange }: UserDetailsSheetProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>{user.full_name}</SheetTitle>
          <SheetDescription className="flex flex-wrap items-center gap-2">
            <span>{user.email}</span>
            <span aria-hidden>·</span>
            <span>Role: {user.role_name}</span>
            <UserStatusBadge status={user.status} />
          </SheetDescription>
        </SheetHeader>
        {/* Loaded only while open, so the list page does not fetch details for every row. */}
        {open ? (
          <div className="flex flex-col gap-6 px-4 pb-6">
            <section className="flex flex-col gap-3">
              <h3 className="text-sm font-medium">Limits</h3>
              <UserQuotaForm userId={user.id} />
            </section>
            <Separator />
            <section className="flex flex-col gap-3">
              <h3 className="text-sm font-medium">Permissions</h3>
              <UserPermissionOverrides userId={user.id} />
            </section>
          </div>
        ) : null}
      </SheetContent>
    </Sheet>
  )
}
