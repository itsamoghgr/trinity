"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"

import { useCreateRole, useSaveRole } from "../role-hooks"
import { ADMIN_ROLE_NAME, type PermissionKey, type Role, type RoleSettings } from "../role-types"
import { RolePermissionChecklist } from "./role-permission-checklist"

/** The backend's defaults for a new role. */
const NEW_ROLE_SETTINGS: RoleSettings = {
  name: "",
  description: "",
  has_no_limits: false,
  default_maximum_instances: 3,
  default_maximum_cpu_cores: 8,
  default_maximum_memory_in_gigabytes: 16,
  default_maximum_disk_in_gigabytes: 200,
  instance_lifetime_in_days: 30,
  deletion_grace_period_in_days: 7,
}
const NEW_ROLE_PERMISSION_KEYS: PermissionKey[] = ["instances.create"]

type NumberField = Exclude<keyof RoleSettings, "name" | "description" | "has_no_limits" | "instance_lifetime_in_days">

const QUOTA_FIELDS: { field: NumberField; label: string }[] = [
  { field: "default_maximum_instances", label: "Instances" },
  { field: "default_maximum_cpu_cores", label: "CPU cores" },
  { field: "default_maximum_memory_in_gigabytes", label: "Memory (GB)" },
  { field: "default_maximum_disk_in_gigabytes", label: "Disk (GB)" },
]

type RoleFormDialogProps = {
  /** Leave out to create a new role. */
  role?: Role
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function RoleFormDialog({ role, open, onOpenChange }: RoleFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-xl">
        {/* Mounted only while open, so it starts fresh every time. */}
        {open ? <RoleForm role={role} onDone={() => onOpenChange(false)} /> : null}
      </DialogContent>
    </Dialog>
  )
}

function RoleForm({ role, onDone }: { role?: Role; onDone: () => void }) {
  const createRole = useCreateRole()
  const saveRole = useSaveRole()
  const [settings, setSettings] = useState<RoleSettings>(() =>
    role
      ? {
          name: role.name,
          description: role.description,
          has_no_limits: role.has_no_limits,
          default_maximum_instances: role.default_maximum_instances,
          default_maximum_cpu_cores: role.default_maximum_cpu_cores,
          default_maximum_memory_in_gigabytes: role.default_maximum_memory_in_gigabytes,
          default_maximum_disk_in_gigabytes: role.default_maximum_disk_in_gigabytes,
          instance_lifetime_in_days: role.instance_lifetime_in_days,
          deletion_grace_period_in_days: role.deletion_grace_period_in_days,
        }
      : NEW_ROLE_SETTINGS
  )
  const [permissionKeys, setPermissionKeys] = useState<PermissionKey[]>(role?.permission_keys ?? NEW_ROLE_PERMISSION_KEYS)

  const isAdminRole = role?.name === ADMIN_ROLE_NAME
  const isSaving = createRole.isPending || saveRole.isPending
  const saveError = createRole.error ?? saveRole.error
  const canSave = settings.name.trim() !== "" && !isSaving

  function changeNumber(field: NumberField, value: string) {
    setSettings({ ...settings, [field]: Math.max(0, Number.parseInt(value, 10) || 0) })
  }

  function submitRole(event: React.FormEvent) {
    event.preventDefault()
    const cleanedSettings = { ...settings, name: settings.name.trim(), description: settings.description.trim() }
    const onSuccess = (savedRole: Role) => {
      toast.success(`Saved role "${savedRole.name}".`)
      onDone()
    }

    if (!role) {
      createRole.mutate({ ...cleanedSettings, permission_keys: permissionKeys }, { onSuccess })
      return
    }
    const permissionsChanged =
      !isAdminRole &&
      (permissionKeys.length !== role.permission_keys.length ||
        permissionKeys.some((key) => !role.permission_keys.includes(key)))
    // A built-in role keeps its name; sending it unchanged is fine, but leave it out to be safe.
    const changes: Partial<RoleSettings> = role.is_system_role
      ? { ...cleanedSettings, name: undefined }
      : cleanedSettings
    saveRole.mutate(
      { roleId: role.id, changes, permissionKeys: permissionsChanged ? permissionKeys : undefined },
      { onSuccess }
    )
  }

  return (
    <form onSubmit={submitRole} className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>{role ? `Edit role "${role.name}"` : "New role"}</DialogTitle>
        <DialogDescription>
          What people with this role may do, and how much they may use unless a user has their own limits.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-2">
        <Label htmlFor="role-name">Name</Label>
        <Input
          id="role-name"
          value={settings.name}
          onChange={(event) => setSettings({ ...settings, name: event.target.value })}
          maxLength={50}
          disabled={role?.is_system_role}
          autoFocus={!role}
        />
        {role?.is_system_role ? (
          <p className="text-xs text-muted-foreground">Built-in roles cannot be renamed.</p>
        ) : null}
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="role-description">Description</Label>
        <Textarea
          id="role-description"
          value={settings.description}
          onChange={(event) => setSettings({ ...settings, description: event.target.value })}
          rows={2}
        />
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">Default limits per person</legend>
        <div className="flex items-center gap-2">
          <Checkbox
            id="role-has-no-limits"
            checked={settings.has_no_limits}
            onCheckedChange={(isChecked) => setSettings({ ...settings, has_no_limits: isChecked === true })}
          />
          <Label htmlFor="role-has-no-limits" className="text-sm font-normal">
            No limits
          </Label>
        </div>
        <p className="text-xs text-muted-foreground">
          {settings.has_no_limits
            ? "People with this role can use as much as the Macs have free, unless they have their own limits."
            : "The most each person with this role may use across all their instances."}
        </p>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {QUOTA_FIELDS.map(({ field, label }) => (
            <div key={field} className="flex flex-col gap-1.5">
              <Label htmlFor={`role-${field}`} className="text-xs text-muted-foreground">
                {label}
              </Label>
              <Input
                id={`role-${field}`}
                type="number"
                min={0}
                value={settings[field]}
                disabled={settings.has_no_limits}
                onChange={(event) => changeNumber(field, event.target.value)}
              />
            </div>
          ))}
        </div>
      </fieldset>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">Instance lifetime</legend>
        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="role-lifetime" className="text-xs text-muted-foreground">
              Expires after (days)
            </Label>
            <Input
              id="role-lifetime"
              type="number"
              min={1}
              value={settings.instance_lifetime_in_days ?? ""}
              disabled={settings.instance_lifetime_in_days === null}
              onChange={(event) =>
                setSettings({
                  ...settings,
                  instance_lifetime_in_days: Math.max(1, Number.parseInt(event.target.value, 10) || 1),
                })
              }
            />
            <div className="flex items-center gap-2 pt-1">
              <Checkbox
                id="role-never-expires"
                checked={settings.instance_lifetime_in_days === null}
                onCheckedChange={(isChecked) =>
                  setSettings({ ...settings, instance_lifetime_in_days: isChecked === true ? null : 30 })
                }
              />
              <Label htmlFor="role-never-expires" className="text-xs font-normal">
                Never expire
              </Label>
            </div>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="role-grace-period" className="text-xs text-muted-foreground">
              Deleted after expiry (days)
            </Label>
            <Input
              id="role-grace-period"
              type="number"
              min={0}
              value={settings.deletion_grace_period_in_days}
              onChange={(event) => changeNumber("deletion_grace_period_in_days", event.target.value)}
            />
          </div>
        </div>
      </fieldset>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">Permissions</legend>
        {isAdminRole ? (
          <p className="text-xs text-muted-foreground">The admin role always has every permission.</p>
        ) : null}
        <RolePermissionChecklist checkedKeys={permissionKeys} onChange={setPermissionKeys} disabled={isAdminRole} />
      </fieldset>

      {saveError ? (
        <p role="alert" className="text-sm text-destructive">
          {saveError.message}
        </p>
      ) : null}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={!canSave}>
          {isSaving ? "Saving…" : role ? "Save role" : "Create role"}
        </Button>
      </DialogFooter>
    </form>
  )
}
