"use client"

import { useState } from "react"
import { KeyRoundIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"

import { useDeleteSshKey } from "../ssh-key-hooks"
import type { SshKey } from "../ssh-key-types"

export function SshKeyRow({ sshKey }: { sshKey: SshKey }) {
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const deleteSshKey = useDeleteSshKey()

  function confirmDelete() {
    deleteSshKey.mutate(sshKey.id, {
      onSuccess: () => toast.success(`SSH key "${sshKey.name}" was deleted.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <li className="flex items-center gap-4 p-4">
      <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-muted">
        <KeyRoundIcon className="size-5 text-muted-foreground" />
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate font-medium">{sshKey.name}</span>
          <Badge variant="outline">{sshKey.key_type}</Badge>
        </div>
        <span className="truncate font-mono text-xs text-muted-foreground" title={sshKey.fingerprint}>
          {sshKey.fingerprint}
        </span>
        <span className="text-xs text-muted-foreground">
          Added {new Date(sshKey.created_at).toLocaleDateString(undefined, { dateStyle: "medium" })}
        </span>
      </div>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setIsConfirmOpen(true)}
        disabled={deleteSshKey.isPending}
        aria-label={`Delete SSH key ${sshKey.name}`}
      >
        <Trash2Icon />
      </Button>
      <ConfirmDialog
        open={isConfirmOpen}
        onOpenChange={setIsConfirmOpen}
        title={`Delete "${sshKey.name}"?`}
        description="It is taken out of every instance that has it; running ones lose it within a few seconds. You can no longer log in with it."
        confirmLabel="Delete key"
        onConfirm={confirmDelete}
        isDestructive
      />
    </li>
  )
}
