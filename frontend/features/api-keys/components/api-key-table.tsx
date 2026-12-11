"use client"

import { useState } from "react"
import { KeyRoundIcon, PlusIcon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { EmptyState } from "@/components/shared/empty-state"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useHasPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

import {
  describeExpiry,
  describeLastUse,
  useEveryonesApiKeys,
  useMyApiKeys,
  useRevokeApiKey,
} from "../api-key-hooks"
import type { ApiKey } from "../api-key-types"
import { CreateApiKeyDialog } from "./create-api-key-dialog"

/** My API keys, and for people with language_models.manage everyone's, each with Revoke. The dialog that
 * makes a key lives here, outside the empty state and the list: making the first key swaps one for the other,
 * and the dialog must stay open to show the new key. */
export function ApiKeyTable() {
  const canManage = useHasPermission("language_models.manage")
  const { data: myKeys, isPending, error } = useMyApiKeys()
  const [isCreating, setIsCreating] = useState(false)
  const createButton = (
    <Button onClick={() => setIsCreating(true)}>
      <PlusIcon /> Create API key
    </Button>
  )

  if (isPending) {
    return <Skeleton className="h-48 w-full rounded-xl" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }

  return (
    <div className="flex flex-col gap-6">
      {myKeys.length === 0 ? (
        <EmptyState
          icon={KeyRoundIcon}
          title="No API keys yet"
          description="Create one to use Trinity's language models from an editor, a script or any tool made for OpenAI."
          action={createButton}
        />
      ) : (
        <Card className="gap-0 py-0">
          <CardHeader className="border-b py-4">
            <CardTitle>API keys</CardTitle>
            <CardDescription>Each key works as you, and its use counts as yours. Up to 10.</CardDescription>
            <CardAction>{createButton}</CardAction>
          </CardHeader>
          <ul className="divide-y">
            {myKeys.map((apiKey) => (
              <ApiKeyRow key={apiKey.id} apiKey={apiKey} />
            ))}
          </ul>
        </Card>
      )}
      {canManage ? <EveryonesKeysCard /> : null}
      <CreateApiKeyDialog open={isCreating} onOpenChange={setIsCreating} />
    </div>
  )
}

function EveryonesKeysCard() {
  const { data: everyonesKeys, error } = useEveryonesApiKeys(true)
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }
  if (!everyonesKeys) {
    return <Skeleton className="h-32 w-full rounded-xl" />
  }
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle>Everyone&rsquo;s keys</CardTitle>
        <CardDescription>
          Revoke a key that leaked or belongs to someone who should no longer use the models. They are told nothing; the
          key just stops working.
        </CardDescription>
      </CardHeader>
      {everyonesKeys.length === 0 ? (
        <p className="p-6 text-sm text-muted-foreground">Nobody has made an API key yet.</p>
      ) : (
        <ul className="divide-y">
          {everyonesKeys.map((apiKey) => (
            <ApiKeyRow key={apiKey.id} apiKey={apiKey} showsOwner />
          ))}
        </ul>
      )}
    </Card>
  )
}

function ApiKeyRow({ apiKey, showsOwner = false }: { apiKey: ApiKey; showsOwner?: boolean }) {
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const revokeApiKey = useRevokeApiKey()
  const expiry = describeExpiry(apiKey.expires_at)
  const lastUse = describeLastUse(apiKey.last_used_at)

  function confirmRevoke() {
    revokeApiKey.mutate(apiKey.id, {
      onSuccess: () => toast.success(`API key "${apiKey.name}" was revoked.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 px-6 py-4">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate font-medium">
          {apiKey.name}
          {showsOwner ? <span className="font-normal text-muted-foreground"> of {apiKey.owner_full_name}</span> : null}
        </span>
        <span className="text-sm text-muted-foreground">
          <span className={cn(lastUse.hasBeenUsed && "text-foreground")}>{lastUse.text}</span>
          <span aria-hidden> · </span>
          <span className={cn(expiry.hasExpired && "text-destructive")}>{expiry.text}</span>
        </span>
      </div>
      <code
        className="rounded-md border bg-muted/50 px-2.5 py-1 font-mono text-xs text-muted-foreground"
        title="The start of the key, to tell keys apart. The whole key was shown only when it was made."
      >
        {apiKey.visible_prefix}…
      </code>
      <Button
        variant="outline"
        size="sm"
        className="text-destructive hover:text-destructive"
        onClick={() => setIsConfirmOpen(true)}
        disabled={revokeApiKey.isPending}
        aria-label={`Revoke ${apiKey.name}`}
      >
        Revoke
      </Button>
      <ConfirmDialog
        open={isConfirmOpen}
        onOpenChange={setIsConfirmOpen}
        title={`Revoke "${apiKey.name}"?`}
        description="Programs using it stop working at once. This cannot be undone; make a new key if needed."
        confirmLabel="Revoke key"
        onConfirm={confirmRevoke}
        isDestructive
      />
    </li>
  )
}
