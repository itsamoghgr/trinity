/** Shapes from the backend's audit_logs module (backend/app/modules/audit_logs/schemas.py). */

export type AuditTargetType =
  | "user"
  | "role"
  | "node"
  | "access_request"
  | "instance"
  | "system_settings"
  | "language_model"
  | "api_key"

export type AuditAction =
  | "user.invited"
  | "user.first_admin_created"
  | "user.role_changed"
  | "user.disabled"
  | "user.enabled"
  | "user.link_created"
  | "user.quota_changed"
  | "user.permissions_changed"
  | "role.created"
  | "role.updated"
  | "role.permissions_changed"
  | "role.deleted"
  | "node.registered"
  | "node.joined"
  | "node.address_changed"
  | "node.join_code_replaced"
  | "node.backup_copy_set"
  | "node.inference_engine_restarted"
  | "node.updated"
  | "node.removed"
  | "access_request.approved"
  | "access_request.rejected"
  | "instance.created"
  | "instance.start_requested"
  | "instance.stop_requested"
  | "instance.delete_requested"
  | "instance.shared"
  | "instance.unshared"
  | "instance.ssh_keys_changed"
  | "instance.port_opened"
  | "instance.port_closed"
  | "instance.automatically_stopped"
  | "instance.automatically_deleted"
  | "instance.automatically_failed"
  | "instance.removed_with_mac"
  | "system_settings.changed"
  | "language_model.added"
  | "language_model.removed"
  | "language_model.loaded"
  | "language_model.unloaded"
  | "api_key.created"
  | "api_key.revoked"

export type AuditLogEntry = {
  id: string
  /** Empty when Trinity itself acted. */
  actor_user_id: string | null
  actor_email: string | null
  action: AuditAction
  target_type: AuditTargetType
  target_id: string | null
  target_name: string
  /** What changed, for example { role: { from: "employee", to: "admin" } }. */
  details: Record<string, unknown>
  created_at: string
}

/** Newest first. next_before asks for the next, older page; it is empty on the last page. */
export type AuditLogPage = {
  entries: AuditLogEntry[]
  next_before: string | null
}

export type AuditLogFilters = {
  targetType?: AuditTargetType
  actorUserId?: string
}
