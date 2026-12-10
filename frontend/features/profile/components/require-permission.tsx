"use client"

import { LockIcon } from "lucide-react"

import { EmptyState } from "@/components/shared/empty-state"

import { useHasAnyPermission } from "../profile-hooks"
import type { PermissionKey } from "../profile-types"

type RequirePermissionProps = {
  /** One permission, or a list of which any one is enough. */
  permissionKey: PermissionKey | PermissionKey[]
  children: React.ReactNode
}

/**
 * Shows a page only to people with the permission, for someone who opens an admin address by hand.
 * The backend refuses their requests anyway; this only replaces a page full of errors with a clear message.
 */
export function RequirePermission({ permissionKey, children }: RequirePermissionProps) {
  const hasPermission = useHasAnyPermission(Array.isArray(permissionKey) ? permissionKey : [permissionKey])

  if (!hasPermission) {
    return (
      <EmptyState
        icon={LockIcon}
        title="Not allowed"
        description="Your role cannot open this page. Ask an admin if you need it."
      />
    )
  }
  return children
}
