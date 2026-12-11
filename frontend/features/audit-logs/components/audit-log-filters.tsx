"use client"

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useUsers } from "@/features/users/user-hooks"

import type { AuditLogFilters, AuditTargetType } from "../audit-log-types"

const EVERYTHING = "everything"
const ANYONE = "anyone"

const TARGET_TYPE_LABELS: Record<AuditTargetType, string> = {
  user: "Users",
  role: "Roles",
  node: "Macs",
  access_request: "Access requests",
  instance: "Instances",
  system_settings: "System settings",
  language_model: "Language models",
  api_key: "API keys",
}

type AuditLogFiltersProps = {
  filters: AuditLogFilters
  onChange: (filters: AuditLogFilters) => void
}

/** Narrow the log down to one kind of thing, or to what one person did. */
export function AuditLogFilters({ filters, onChange }: AuditLogFiltersProps) {
  const { data: users = [] } = useUsers()
  const sortedUsers = [...users].sort((first, second) => first.full_name.localeCompare(second.full_name))

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Select
        value={filters.targetType ?? EVERYTHING}
        onValueChange={(value) =>
          onChange({ ...filters, targetType: value === EVERYTHING ? undefined : (value as AuditTargetType) })
        }
      >
        <SelectTrigger className="w-44" aria-label="What changed">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={EVERYTHING}>Everything</SelectItem>
          {Object.entries(TARGET_TYPE_LABELS).map(([targetType, label]) => (
            <SelectItem key={targetType} value={targetType}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select
        value={filters.actorUserId ?? ANYONE}
        onValueChange={(value) => onChange({ ...filters, actorUserId: value === ANYONE ? undefined : value })}
      >
        <SelectTrigger className="w-52" aria-label="Done by">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ANYONE}>Done by anyone</SelectItem>
          {sortedUsers.map((user) => (
            <SelectItem key={user.id} value={user.id}>
              {user.full_name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
