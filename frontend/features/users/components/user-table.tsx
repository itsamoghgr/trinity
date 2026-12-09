"use client"

import { useState } from "react"
import { SearchIcon, SearchXIcon } from "lucide-react"

import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { useUsers } from "../user-hooks"
import type { User } from "../user-types"
import { InviteUserDialog } from "./invite-user-dialog"
import { COLUMN_VISIBILITY, UserRow } from "./user-row"

function matchesSearch(user: User, searchText: string): boolean {
  const search = searchText.trim().toLowerCase()
  return [user.full_name, user.email, user.role_name, user.status].some((value) =>
    value.toLowerCase().includes(search)
  )
}

/** Everyone with a Trinity account, with search and, for people who manage users, the Invite button. */
export function UserTable() {
  const { data: users, isPending, error } = useUsers()
  const canManageUsers = useHasPermission("users.manage")
  const [searchText, setSearchText] = useState("")

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  const matchingUsers = users
    .filter((user) => matchesSearch(user, searchText))
    .sort((first, second) => first.full_name.localeCompare(second.full_name))

  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        <span className="mr-auto text-sm font-medium">
          {users.length} {users.length === 1 ? "user" : "users"}
        </span>
        <div className="relative w-full sm:w-64">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            placeholder="Search users"
            aria-label="Search users"
            className="pl-9"
          />
        </div>
        {canManageUsers ? <InviteUserDialog /> : null}
      </div>
      {matchingUsers.length === 0 ? (
        <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <SearchXIcon className="size-6" />
          No user matches &ldquo;{searchText}&rdquo;.
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">Name</TableHead>
              <TableHead className={COLUMN_VISIBILITY.email}>Email</TableHead>
              <TableHead>Role</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className={COLUMN_VISIBILITY.joined}>Added</TableHead>
              <TableHead className="pr-4">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {matchingUsers.map((user) => (
              <UserRow key={user.id} user={user} />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  )
}
