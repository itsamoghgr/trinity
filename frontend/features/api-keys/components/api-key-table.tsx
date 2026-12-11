"use client"

import { useState } from "react"
import { KeyRoundIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/shared/confirm-dialog"
import { EmptyState } from "@/components/shared/empty-state"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useHasPermission } from "@/features/profile/profile-hooks"
import { cn } from "@/lib/utils"

import { describeExpiry, useEveryonesApiKeys, useMyApiKeys, useRevokeApiKey } from "../api-key-hooks"
import type { ApiKey } from "../api-key-types"
import { CreateApiKeyDialog } from "./create-api-key-dialog"

function describeLastUse(lastUsedAt: string | null): string {
  return lastUsedAt === null
    ? "Never used"
    : `Last used ${new Date(lastUsedAt).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`
}

/** My API keys, and for people with language_models.manage everyone's, each with Revoke. */
export function ApiKeyTable() {
  const canManage = useHasPermission("language_models.manage")
  const { data: myKeys, isPending, error } = useMyApiKeys()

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
          action={<CreateApiKeyDialog />}
        />
      ) : (
        <Card className="gap-0 py-0">
          <CardHeader className="border-b py-4">
            <CardTitle>API keys</CardTitle>
            <CardDescription>Each key works as you, and its use counts as yours. Up to 10.</CardDescription>
            <CardAction>
              <CreateApiKeyDialog />
            </CardAction>
          </CardHeader>
          <ul className="divide-y">
            {myKeys.map((apiKey) => (
              <ApiKeyRow key={apiKey.id} apiKey={apiKey} />
            ))}
          </ul>
        </Card>
      )}
      {canManage ? <EveryonesKeysCard /> : null}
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

  function confirmRevoke() {
    revokeApiKey.mutate(apiKey.id, {
      onSuccess: () => toast.success(`API key "${apiKey.name}" was revoked.`),
      onError: (error) => toast.error(error.message),
    })
  }

  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-1 px-6 py-3.5">
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="truncate font-medium">
          {apiKey.name}
          {showsOwner ? <span className="font-normal text-muted-foreground"> of {apiKey.owner_full_name}</span> : null}
        </span>
        <code className="font-mono text-xs text-muted-foreground">{apiKey.visible_prefix}…</code>
      </div>
      <div className="flex flex-col text-sm sm:items-end">
        <span className={cn(expiry.hasExpired && "text-destructive")}>{expiry.text}</span>
        <span className="text-xs text-muted-foreground">{describeLastUse(apiKey.last_used_at)}</span>
      </div>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setIsConfirmOpen(true)}
        disabled={revokeApiKey.isPending}
        aria-label={`Revoke ${apiKey.name}`}
      >
        <Trash2Icon />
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
