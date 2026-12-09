"use client"

import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { useHasPermission } from "@/features/profile/profile-hooks"

import { useReplaceUserQuotaOverrides, useUserQuota } from "../user-hooks"
import type { QuotaOverrideValues, QuotaValues, UserQuota } from "../user-types"

const QUOTA_FIELDS: { field: keyof QuotaValues; label: string; unit?: string }[] = [
  { field: "maximum_instances", label: "Instances" },
  { field: "maximum_cpu_cores", label: "CPU cores" },
  { field: "maximum_memory_in_gigabytes", label: "Memory", unit: "GB" },
  { field: "maximum_disk_in_gigabytes", label: "Disk", unit: "GB" },
]

/** Text in the four boxes; an empty box means "use the role's default". */
type OverrideTexts = Record<keyof QuotaValues, string>

function describeLimit(maximum: number | null, unit?: string): string {
  return maximum === null ? "No limit" : `${maximum}${unit ? ` ${unit}` : ""}`
}

function toTexts(overrides: QuotaOverrideValues): OverrideTexts {
  return {
    maximum_instances: overrides.maximum_instances?.toString() ?? "",
    maximum_cpu_cores: overrides.maximum_cpu_cores?.toString() ?? "",
    maximum_memory_in_gigabytes: overrides.maximum_memory_in_gigabytes?.toString() ?? "",
    maximum_disk_in_gigabytes: overrides.maximum_disk_in_gigabytes?.toString() ?? "",
  }
}

function toOverrides(texts: OverrideTexts, hasNoLimits: boolean): QuotaOverrideValues {
  const read = (text: string) => (text.trim() === "" ? null : Math.max(0, Number.parseInt(text, 10) || 0))
  return {
    has_no_limits: hasNoLimits,
    maximum_instances: read(texts.maximum_instances),
    maximum_cpu_cores: read(texts.maximum_cpu_cores),
    maximum_memory_in_gigabytes: read(texts.maximum_memory_in_gigabytes),
    maximum_disk_in_gigabytes: read(texts.maximum_disk_in_gigabytes),
  }
}

/** One person's limits. Leave a box empty to use the role's default; people with quotas.manage can change them. */
export function UserQuotaForm({ userId }: { userId: string }) {
  const { data: quota, isPending, error } = useUserQuota(userId)

  if (isPending) {
    return <Skeleton className="h-32 w-full rounded-lg" />
  }
  if (error) {
    return <p className="text-sm text-destructive">{error.message}</p>
  }
  // Keyed on the saved values, so the boxes reset after saving.
  return <QuotaFields key={JSON.stringify(quota.overrides)} userId={userId} quota={quota} />
}

function QuotaFields({ userId, quota }: { userId: string; quota: UserQuota }) {
  const canManageQuotas = useHasPermission("quotas.manage")
  const replaceOverrides = useReplaceUserQuotaOverrides()
  const [texts, setTexts] = useState<OverrideTexts>(() => toTexts(quota.overrides))
  const [hasNoLimits, setHasNoLimits] = useState(quota.overrides.has_no_limits)

  const hasChanges =
    JSON.stringify(toOverrides(texts, hasNoLimits)) !==
    JSON.stringify(toOverrides(toTexts(quota.overrides), quota.overrides.has_no_limits))

  function saveOverrides(event: React.FormEvent) {
    event.preventDefault()
    replaceOverrides.mutate(
      { userId, overrides: toOverrides(texts, hasNoLimits) },
      {
        onSuccess: () => toast.success("Saved limits."),
        onError: (error) => toast.error(error.message),
      }
    )
  }

  return (
    <form onSubmit={saveOverrides} className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <Checkbox
          id="quota-has-no-limits"
          checked={hasNoLimits}
          disabled={!canManageQuotas}
          onCheckedChange={(isChecked) => setHasNoLimits(isChecked === true)}
        />
        <Label htmlFor="quota-has-no-limits" className="text-sm font-normal">
          No limits for this person
        </Label>
      </div>
      <div className="grid grid-cols-2 gap-3">
        {QUOTA_FIELDS.map(({ field, label, unit }) => {
          const roleDefault = quota.role_defaults[field]
          return (
            <div key={field} className="flex flex-col gap-1.5">
              <Label htmlFor={`quota-${field}`} className="text-xs text-muted-foreground">
                {label}
                {unit ? ` (${unit})` : ""}
              </Label>
              <Input
                id={`quota-${field}`}
                type="number"
                min={0}
                value={texts[field]}
                placeholder={`${roleDefault === null ? "No limit" : roleDefault} (role)`}
                disabled={!canManageQuotas || hasNoLimits}
                onChange={(event) => setTexts({ ...texts, [field]: event.target.value })}
              />
              <span className="text-xs text-muted-foreground">
                Applies: {describeLimit(quota.effective[field], unit)}
              </span>
            </div>
          )
        })}
      </div>
      {canManageQuotas ? (
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-muted-foreground">Leave a box empty to use the role&apos;s default.</span>
          <Button type="submit" size="sm" disabled={!hasChanges || replaceOverrides.isPending}>
            {replaceOverrides.isPending ? "Saving…" : "Save limits"}
          </Button>
        </div>
      ) : null}
    </form>
  )
}
