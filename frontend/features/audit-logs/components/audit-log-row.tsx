import { TableCell, TableRow } from "@/components/ui/table"

import type { AuditAction, AuditLogEntry } from "../audit-log-types"

/** Which columns hide on narrow screens. The table header uses the same classes. */
export const COLUMN_VISIBILITY = {
  details: "hidden lg:table-cell",
}

const ACTION_LABELS: Record<AuditAction, string> = {
  "user.invited": "invited",
  "user.first_admin_created": "set up Trinity as the first admin:",
  "user.role_changed": "changed the role of",
  "user.disabled": "disabled",
  "user.enabled": "enabled",
  "user.link_created": "created a link for",
  "user.quota_changed": "changed the limits of",
  "user.permissions_changed": "changed the permissions of",
  "role.created": "created role",
  "role.updated": "changed role",
  "role.permissions_changed": "changed the permissions of role",
  "role.deleted": "deleted role",
  "node.registered": "added Mac",
  "node.joined": "added with the join code: Mac",
  "node.address_changed": "followed the new address of Mac",
  "node.join_code_replaced": "made a new",
  "node.backup_copy_set": "set up database backup copies on Mac",
  "node.inference_engine_restarted": "restarted the language model engine (exo) on Mac",
  "node.updated": "changed Mac",
  "node.removed": "removed Mac",
  "access_request.approved": "approved the access request of",
  "access_request.rejected": "rejected the access request of",
  "instance.created": "created instance",
  "instance.start_requested": "started instance",
  "instance.stop_requested": "stopped instance",
  "instance.delete_requested": "deleted instance",
  "instance.shared": "shared instance",
  "instance.unshared": "stopped sharing instance",
  "instance.ssh_keys_changed": "changed the SSH keys of instance",
  "instance.port_opened": "opened a port of instance",
  "instance.port_closed": "closed a port of instance",
  "instance.automatically_stopped": "stopped instance",
  "instance.automatically_deleted": "deleted instance",
  "instance.automatically_failed": "marked as failed (stuck)",
  "instance.removed_with_mac": "removed, with its Mac, instance",
  "system_settings.changed": "changed the",
  "language_model.added": "added the language model",
  "language_model.removed": "removed the language model",
  "language_model.loaded": "loaded the language model",
  "language_model.unloaded": "unloaded the language model",
  "api_key.created": "created the API key",
  "api_key.revoked": "revoked the API key",
}

function describeValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "—"
  }
  if (Array.isArray(value)) {
    return value.length === 0 ? "none" : value.join(", ")
  }
  return String(value)
}

/** One readable line per detail, for example "role: employee → admin". User ids are shown as names. */
function describeDetails(details: Record<string, unknown>, userNames: Map<string, string>): string[] {
  return Object.entries(details).map(([field, value]) => {
    if (field === "owner_user_id" && typeof value === "string") {
      return `owner: ${userNames.get(value) ?? "a removed user"}`
    }
    const label = field.replaceAll("_", " ")
    if (value && typeof value === "object" && !Array.isArray(value) && ("from" in value || "to" in value)) {
      const change = value as { from?: unknown; to?: unknown }
      return `${label}: ${describeValue(change.from)} → ${describeValue(change.to)}`
    }
    return `${label}: ${describeValue(value)}`
  })
}

function formatTime(isoDate: string): string {
  return new Date(isoDate).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  })
}

type AuditLogRowProps = {
  entry: AuditLogEntry
  /** Current names of people by id, for the actor and for owners in the details. */
  userNames: Map<string, string>
}

export function AuditLogRow({ entry, userNames }: AuditLogRowProps) {
  const actor =
    entry.actor_user_id === null
      ? "Trinity"
      : (userNames.get(entry.actor_user_id) ?? entry.actor_email ?? "A removed user")
  const detailLines = describeDetails(entry.details, userNames)

  return (
    <TableRow className="align-top">
      <TableCell className="pl-4 whitespace-nowrap text-muted-foreground tabular-nums">
        <time dateTime={entry.created_at} title={new Date(entry.created_at).toLocaleString()}>
          {formatTime(entry.created_at)}
        </time>
      </TableCell>
      <TableCell className="whitespace-normal">
        <span className="font-medium">{actor}</span> {ACTION_LABELS[entry.action] ?? entry.action}{" "}
        <span className="font-medium">{entry.target_name}</span>
        {/* On narrow screens the details column is hidden, so show the details under the sentence. */}
        {detailLines.length > 0 ? (
          <ul className="mt-1 text-xs text-muted-foreground lg:hidden">
            {detailLines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : null}
      </TableCell>
      <TableCell className={`${COLUMN_VISIBILITY.details} pr-4 whitespace-normal text-xs text-muted-foreground`}>
        {detailLines.length > 0 ? (
          <ul className="flex flex-col gap-0.5">
            {detailLines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : (
          "—"
        )}
      </TableCell>
    </TableRow>
  )
}
