"use client"

import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { useMyProfile } from "@/features/profile/profile-hooks"

import { usePermissions } from "../role-hooks"
import type { PermissionKey } from "../role-types"

type RolePermissionChecklistProps = {
  checkedKeys: PermissionKey[]
  onChange: (checkedKeys: PermissionKey[]) => void
  /** For the admin role, which always has every permission. */
  disabled?: boolean
}

/**
 * One checkbox per permission. A permission I do not have myself is greyed out:
 * the backend does not let anyone hand out more than they have.
 */
export function RolePermissionChecklist({ checkedKeys, onChange, disabled = false }: RolePermissionChecklistProps) {
  const { data: permissions, isPending } = usePermissions()
  const { data: myProfile } = useMyProfile()

  if (isPending || !permissions) {
    return <Skeleton className="h-40 w-full rounded-lg" />
  }

  function toggle(permissionKey: PermissionKey, isChecked: boolean) {
    onChange(isChecked ? [...checkedKeys, permissionKey] : checkedKeys.filter((key) => key !== permissionKey))
  }

  return (
    <ul className="flex flex-col divide-y rounded-lg border">
      {permissions.map((permission) => {
        const iHaveIt = myProfile?.permission_keys.includes(permission.key) ?? false
        const checkboxId = `permission-${permission.key}`
        return (
          <li key={permission.key} className="flex items-start gap-3 px-3 py-2.5">
            <Checkbox
              id={checkboxId}
              className="mt-0.5"
              checked={disabled || checkedKeys.includes(permission.key)}
              disabled={disabled || !iHaveIt}
              onCheckedChange={(isChecked) => toggle(permission.key, isChecked === true)}
            />
            <Label htmlFor={checkboxId} className="flex flex-col items-start gap-0.5 font-normal">
              <span>{permission.description}</span>
              <span className="font-mono text-xs text-muted-foreground">{permission.key}</span>
            </Label>
          </li>
        )
      })}
    </ul>
  )
}
