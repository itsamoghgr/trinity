"use client"

import { useState } from "react"
import { EllipsisIcon, PencilIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { TableCell, TableRow } from "@/components/ui/table"

import { useDeleteRole } from "../role-hooks"
import { ADMIN_ROLE_NAME, type Role } from "../role-types"
import { RoleFormDialog } from "./role-form-dialog"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  limits: "hidden md:table-cell",
  lifetime: "hidden lg:table-cell",
}

type RoleRowProps = {
  role: Role
  /** How many people have this role, when known. */
  userCount?: number
}

export function RoleRow({ role, userCount }: RoleRowProps) {
  const [isEditOpen, setIsEditOpen] = useState(false)
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const deleteRole = useDeleteRole()

  const permissionCount = role.name === ADMIN_ROLE_NAME ? "All" : `${role.permission_keys.length}`

  function confirmDelete() {
    deleteRole.mutate(role.id, {
      onSuccess: () => toast.success(`Deleted role "${role.name}".`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <TableRow>
      <TableCell className="pl-4">
        <div className="flex items-center gap-2">
          <span className="font-medium">{role.name}</span>
          {role.is_system_role ? <Badge variant="secondary">Built-in</Badge> : null}
        </div>
        {role.description ? (
          <span className="block max-w-sm truncate text-xs text-muted-foreground">{role.description}</span>
        ) : null}
      </TableCell>
      <TableCell className="text-muted-foreground tabular-nums">{userCount ?? "—"}</TableCell>
      <TableCell className="text-muted-foreground tabular-nums">{permissionCount}</TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.limits} text-muted-foreground tabular-nums`}>
        {role.has_no_limits ? (
          "No limits"
        ) : (
          <>
            {role.default_maximum_instances} instances · {role.default_maximum_cpu_cores} CPU ·{" "}
            {role.default_maximum_memory_in_gigabytes} GB · {role.default_maximum_disk_in_gigabytes} GB
          </>
        )}
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.lifetime} text-muted-foreground`}>
        {role.instance_lifetime_in_days === null ? "Never expire" : `${role.instance_lifetime_in_days} days`}
      </TableCell>
      <TableCell className="w-10 pr-4 text-right">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${role.name}`}>
              <EllipsisIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => setIsEditOpen(true)}>
              <PencilIcon /> Edit
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              variant="destructive"
              disabled={role.is_system_role || deleteRole.isPending}
              onClick={() => setIsDeleteOpen(true)}
            >
              <Trash2Icon /> Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <RoleFormDialog role={role} open={isEditOpen} onOpenChange={setIsEditOpen} />
        <ConfirmDialog
          open={isDeleteOpen}
          onOpenChange={setIsDeleteOpen}
          title={`Delete role "${role.name}"?`}
          description="This cannot be undone. A role that people still have cannot be deleted: move them to another role first."
          confirmLabel="Delete role"
          onConfirm={confirmDelete}
          isDestructive
        />
      </TableCell>
    </TableRow>
  )
}
