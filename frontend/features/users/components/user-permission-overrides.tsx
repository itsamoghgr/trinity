"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useHasPermission, useMyProfile } from "@/features/profile/profile-hooks"
import { usePermissions } from "@/features/roles/role-hooks"
import { cn } from "@/lib/utils"

import { useEffectivePermissions, useReplacePermissionOverrides } from "../user-hooks"
import type { EffectivePermissions, PermissionKey, PermissionOverride, PermissionOverrideEffect } from "../user-types"

/** "role" means no override: the person gets whatever their role gives. */
type Choice = "role" | PermissionOverrideEffect

type UserPermissionOverridesProps = {
  userId: string
}

/**
 * What one person may do. People with roles.manage can grant or deny single permissions
 * on top of the role; everyone else who can see users gets a read-only list.
 */
export function UserPermissionOverrides({ userId }: UserPermissionOverridesProps) {
  const { data: effectivePermissions, isPending, error } = useEffectivePermissions(userId)
  const canManageRoles = useHasPermission("roles.manage")

  if (isPending) {
    return <Skeleton className="h-40 w-full rounded-lg" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }
  if (!canManageRoles) {
    return <ReadOnlyPermissions effectivePermissions={effectivePermissions} />
  }
  // Keyed on the saved overrides, so the choices reset after saving.
  return (
    <OverrideChoices
      key={JSON.stringify(effectivePermissions.overrides)}
      userId={userId}
      effectivePermissions={effectivePermissions}
    />
  )
}

function ReadOnlyPermissions({ effectivePermissions }: { effectivePermissions: EffectivePermissions }) {
  if (effectivePermissions.effective_permission_keys.length === 0) {
    return <p className="text-sm text-muted-foreground">No permissions.</p>
  }
  return (
    <ul className="flex flex-wrap gap-1.5">
      {effectivePermissions.effective_permission_keys.map((permissionKey) => (
        <li key={permissionKey} className="rounded-md bg-muted px-2 py-0.5 font-mono text-xs">
          {permissionKey}
        </li>
      ))}
    </ul>
  )
}

function choicesFrom(overrides: PermissionOverride[]): Map<PermissionKey, Choice> {
  return new Map(overrides.map((override) => [override.permission_key, override.effect]))
}

function OverrideChoices({ userId, effectivePermissions }: UserPermissionOverridesProps & {
  effectivePermissions: EffectivePermissions
}) {
  const { data: permissions = [] } = usePermissions()
  const { data: myProfile } = useMyProfile()
  const replaceOverrides = useReplacePermissionOverrides()
  const [choices, setChoices] = useState(() => choicesFrom(effectivePermissions.overrides))

  const isMe = userId === myProfile?.id
  const chosenOverrides: PermissionOverride[] = [...choices.entries()]
    .filter((entry): entry is [PermissionKey, PermissionOverrideEffect] => entry[1] !== "role")
    .map(([permissionKey, effect]) => ({ permission_key: permissionKey, effect }))
  const savedOverrides = choicesFrom(effectivePermissions.overrides)
  const hasChanges =
    chosenOverrides.length !== savedOverrides.size ||
    chosenOverrides.some((override) => savedOverrides.get(override.permission_key) !== override.effect)

  function choose(permissionKey: PermissionKey, choice: Choice) {
    setChoices(new Map(choices).set(permissionKey, choice))
  }

  function saveOverrides() {
    replaceOverrides.mutate(
      { userId, overrides: chosenOverrides },
      {
        onSuccess: () => toast.success("Saved permissions."),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <div className="flex flex-col gap-3">
      {isMe ? (
        <p className="text-xs text-muted-foreground">You cannot change your own permissions.</p>
      ) : null}
      <ul className="flex flex-col divide-y rounded-lg border">
        {permissions.map((permission) => {
          const fromRole = effectivePermissions.role_permission_keys.includes(permission.key)
          const choice = choices.get(permission.key) ?? "role"
          const isAllowed = choice === "role" ? fromRole : choice === "grant"
          return (
            <li key={permission.key} className="flex items-center gap-3 px-3 py-2">
              <div className="flex min-w-0 flex-1 flex-col">
                <span className={cn("text-sm", !isAllowed && "text-muted-foreground line-through")}>
                  {permission.description}
                </span>
                <span className="font-mono text-xs text-muted-foreground">{permission.key}</span>
              </div>
              <Select
                value={choice}
                onValueChange={(value) => choose(permission.key, value as Choice)}
                disabled={isMe}
              >
                <SelectTrigger size="sm" className="w-36 shrink-0" aria-label={`Override for ${permission.key}`}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="role">Role ({fromRole ? "yes" : "no"})</SelectItem>
                  <SelectItem value="grant">Grant</SelectItem>
                  <SelectItem value="deny">Deny</SelectItem>
                </SelectContent>
              </Select>
            </li>
          )
        })}
      </ul>
      {isMe ? null : (
        <div className="flex justify-end">
          <Button size="sm" onClick={saveOverrides} disabled={!hasChanges || replaceOverrides.isPending}>
            {replaceOverrides.isPending ? "Saving…" : "Save permissions"}
          </Button>
        </div>
      )}
    </div>
  )
}
