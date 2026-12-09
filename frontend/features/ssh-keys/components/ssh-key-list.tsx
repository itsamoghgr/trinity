"use client"

import { KeyRoundIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

import { useMySshKeys } from "../ssh-key-hooks"
import { AddSshKeyDialog } from "./add-ssh-key-dialog"
import { SshKeyRow } from "./ssh-key-row"

export function SshKeyList() {
  const { data: sshKeys, isPending, error } = useMySshKeys()

  if (isPending) {
    return <Skeleton className="h-48 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }
  if (sshKeys.length === 0) {
    return (
      <EmptyState
        icon={KeyRoundIcon}
        title="No SSH keys yet"
        description="Add the public key of your computer. Without one you cannot connect to your instances."
        action={<AddSshKeyDialog />}
      />
    )
  }

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>SSH keys</CardTitle>
        <CardDescription>Copied into every instance you create.</CardDescription>
        <CardAction>
          <AddSshKeyDialog />
        </CardAction>
      </CardHeader>
      <ul className="divide-y">
        {sshKeys.map((sshKey) => (
          <SshKeyRow key={sshKey.id} sshKey={sshKey} />
        ))}
      </ul>
    </Card>
  )
}
