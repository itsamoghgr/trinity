"use client"

import { useState } from "react"
import { SearchIcon, SearchXIcon, ServerIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useHasPermission } from "@/features/profile/profile-hooks"
import { useUsers } from "@/features/users/user-hooks"

import { useEveryonesInstances, useMyInstances } from "../instance-hooks"
import type { Instance } from "../instance-types"
import { CreateInstanceDialog } from "./create-instance-dialog"
import { COLUMN_VISIBILITY, InstanceRow } from "./instance-row"

type ListScope = "mine" | "everyone"

function matchesSearch(instance: Instance, searchText: string, ownerName: string): boolean {
  const search = searchText.trim().toLowerCase()
  return [instance.name, instance.status, instance.node_name ?? "", instance.image_name, ownerName].some((value) =>
    value.toLowerCase().includes(search)
  )
}

/**
 * My instances in one full-width list, with search and the Create button above it.
 * People with instances.view_all can switch to everyone's instances, with an Owner column.
 */
export function InstanceTable() {
  const canViewAllInstances = useHasPermission("instances.view_all")
  const [listScope, setListScope] = useState<ListScope>("mine")
  const [searchText, setSearchText] = useState("")
  const showsEveryone = canViewAllInstances && listScope === "everyone"

  const myInstances = useMyInstances()
  const everyonesInstances = useEveryonesInstances(showsEveryone)
  const { data: users = [] } = useUsers()
  const { data: instances, isPending, error } = showsEveryone ? everyonesInstances : myInstances

  if (isPending) {
    return <Skeleton className="h-64 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  const visibleInstances = instances.filter((instance) => instance.status !== "deleted")
  if (visibleInstances.length === 0 && !canViewAllInstances) {
    return (
      <EmptyState
        icon={ServerIcon}
        title="No instances yet"
        description="Create a Linux machine on the office Mac Studios. It is ready in a minute or two."
        action={<CreateInstanceDialog />}
      />
    )
  }

  const userNames = new Map(users.map((user) => [user.id, user.full_name]))
  const ownerNameOf = (instance: Instance) => userNames.get(instance.owner_user_id) ?? "Unknown"
  const matchingInstances = visibleInstances.filter((instance) =>
    matchesSearch(instance, searchText, showsEveryone ? ownerNameOf(instance) : "")
  )

  return (
    <Card className="gap-0 py-0">
      <div className="flex flex-wrap items-center gap-3 border-b p-4">
        {canViewAllInstances ? (
          <Tabs value={listScope} onValueChange={(value) => setListScope(value as ListScope)}>
            <TabsList>
              <TabsTrigger value="mine">Mine</TabsTrigger>
              <TabsTrigger value="everyone">Everyone</TabsTrigger>
            </TabsList>
          </Tabs>
        ) : null}
        <span className="mr-auto text-sm font-medium">
          {visibleInstances.length} {visibleInstances.length === 1 ? "instance" : "instances"}
        </span>
        <div className="relative w-full sm:w-64">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            placeholder="Search instances"
            aria-label="Search instances"
            className="pl-9"
          />
        </div>
        <CreateInstanceDialog />
      </div>
      {visibleInstances.length === 0 ? (
        <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <ServerIcon className="size-6" />
          {showsEveryone ? "Nobody has an instance yet." : "You have no instances yet."}
        </div>
      ) : matchingInstances.length === 0 ? (
        <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <SearchXIcon className="size-6" />
          No instance matches &ldquo;{searchText}&rdquo;.
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">Name</TableHead>
              {showsEveryone ? <TableHead className={COLUMN_VISIBILITY.owner}>Owner</TableHead> : null}
              <TableHead>Status</TableHead>
              <TableHead className={COLUMN_VISIBILITY.size}>Size</TableHead>
              <TableHead className={COLUMN_VISIBILITY.node}>Mac</TableHead>
              <TableHead className={COLUMN_VISIBILITY.expires}>Expires</TableHead>
              <TableHead>Connect</TableHead>
              <TableHead className="w-10 pr-4">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {matchingInstances.map((instance) => (
              <InstanceRow
                key={instance.id}
                instance={instance}
                ownerName={showsEveryone ? ownerNameOf(instance) : undefined}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  )
}
