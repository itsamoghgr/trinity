"use client"

import { useState } from "react"
import { PlusIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useUsers } from "@/features/users/user-hooks"

import { useRoles } from "../role-hooks"
import { COLUMN_VISIBILITY, RoleRow } from "./role-row"
import { RoleFormDialog } from "./role-form-dialog"

/** Every role with its limits and permissions, and the New role button. */
export function RoleTable() {
  const { data: roles, isPending, error } = useRoles()
  const { data: users } = useUsers()
  const [isCreateOpen, setIsCreateOpen] = useState(false)

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  // Built-in roles first, then the rest by name.
  const sortedRoles = [...roles].sort(
    (first, second) =>
      Number(second.is_system_role) - Number(first.is_system_role) || first.name.localeCompare(second.name)
  )
  const userCountOf = (roleId: string) => users?.filter((user) => user.role_id === roleId).length

  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        <span className="mr-auto text-sm font-medium">
          {roles.length} {roles.length === 1 ? "role" : "roles"}
        </span>
        <Button onClick={() => setIsCreateOpen(true)}>
          <PlusIcon /> New role
        </Button>
        <RoleFormDialog open={isCreateOpen} onOpenChange={setIsCreateOpen} />
      </div>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-4">Name</TableHead>
            <TableHead>People</TableHead>
            <TableHead>Permissions</TableHead>
            <TableHead className={COLUMN_VISIBILITY.limits}>Default limits</TableHead>
            <TableHead className={COLUMN_VISIBILITY.lifetime}>Instance lifetime</TableHead>
            <TableHead className="pr-4">
              <span className="sr-only">Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {sortedRoles.map((role) => (
            <RoleRow key={role.id} role={role} userCount={userCountOf(role.id)} />
          ))}
        </TableBody>
      </Table>
    </Card>
  )
}
