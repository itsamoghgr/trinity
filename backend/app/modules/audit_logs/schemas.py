"""Request and response shapes for the audit log, and the actions other modules record."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict


class AuditActor(Protocol):
    """Whoever did something: anything with an id and an email, such as the logged-in user.

    A Protocol, so modules can pass their own user object without this module depending on the users module.
    """

    @property
    def id(self) -> uuid.UUID: ...

    @property
    def email(self) -> str: ...


class AuditTargetType(StrEnum):
    USER = "user"
    ROLE = "role"
    NODE = "node"
    ACCESS_REQUEST = "access_request"
    INSTANCE = "instance"
    SYSTEM_SETTINGS = "system_settings"
    LANGUAGE_MODEL = "language_model"
    API_KEY = "api_key"
    MAC_ACCOUNT = "mac_account"
    MAC_ACCESS_REQUEST = "mac_access_request"


class AuditAction(StrEnum):
    """Every action that is recorded. The part before the dot is the target type."""

    USER_INVITED = "user.invited"
    # The first admin, created on the setup page; the actor is that person.
    USER_FIRST_ADMIN_CREATED = "user.first_admin_created"
    USER_ROLE_CHANGED = "user.role_changed"
    USER_DISABLED = "user.disabled"
    USER_ENABLED = "user.enabled"
    USER_LINK_CREATED = "user.link_created"
    USER_QUOTA_CHANGED = "user.quota_changed"
    USER_PERMISSIONS_CHANGED = "user.permissions_changed"

    ROLE_CREATED = "role.created"
    ROLE_UPDATED = "role.updated"
    ROLE_PERMISSIONS_CHANGED = "role.permissions_changed"
    ROLE_DELETED = "role.deleted"

    NODE_REGISTERED = "node.registered"
    # A Mac that added itself with the join code (setup-mac.sh node); no actor.
    NODE_JOINED = "node.joined"
    NODE_UPDATED = "node.updated"
    # The Mac reported a new IP address and Trinity followed it; no actor.
    NODE_ADDRESS_CHANGED = "node.address_changed"
    NODE_REMOVED = "node.removed"
    # An admin made a new join code; target_id is empty.
    NODE_JOIN_CODE_REPLACED = "node.join_code_replaced"
    # setup-mac.sh set how database backups are copied to or from this Mac; no actor.
    NODE_BACKUP_COPY_SET = "node.backup_copy_set"
    # An admin restarted exo (which runs the language models) on this Mac.
    NODE_INFERENCE_ENGINE_RESTARTED = "node.inference_engine_restarted"

    ACCESS_REQUEST_APPROVED = "access_request.approved"
    ACCESS_REQUEST_REJECTED = "access_request.rejected"

    INSTANCE_CREATED = "instance.created"
    INSTANCE_START_REQUESTED = "instance.start_requested"
    INSTANCE_STOP_REQUESTED = "instance.stop_requested"
    INSTANCE_DELETE_REQUESTED = "instance.delete_requested"
    INSTANCE_SHARED = "instance.shared"
    INSTANCE_UNSHARED = "instance.unshared"
    # The owner (or an admin) changed which of the owner's SSH keys may log in.
    INSTANCE_SSH_KEYS_CHANGED = "instance.ssh_keys_changed"
    # The owner (or an admin) opened or closed a TCP port in a bridged instance's firewall.
    INSTANCE_PORT_OPENED = "instance.port_opened"
    INSTANCE_PORT_CLOSED = "instance.port_closed"
    # Done by Trinity itself (no actor); details say why, for example {"reason": "expired"}.
    INSTANCE_AUTOMATICALLY_STOPPED = "instance.automatically_stopped"
    INSTANCE_AUTOMATICALLY_DELETED = "instance.automatically_deleted"
    INSTANCE_AUTOMATICALLY_FAILED = "instance.automatically_failed"
    # An admin removed a Mac that stopped reporting for good; its instances went with it.
    INSTANCE_REMOVED_WITH_MAC = "instance.removed_with_mac"

    # A person got their own account on the Macs (mac_accounts.use); details hold its macOS username.
    MAC_ACCOUNT_CREATED = "mac_account.created"
    # Someone with mac_accounts.manage took a person's access away; the account is locked on every Mac.
    MAC_ACCOUNT_ACCESS_TAKEN_AWAY = "mac_account.access_taken_away"
    # Someone with mac_accounts.manage asked for a locked account's files to be deleted now, not after 30 days.
    MAC_ACCOUNT_FILES_DELETION_REQUESTED = "mac_account.files_deletion_requested"
    # The actor is the person asking.
    MAC_ACCESS_REQUEST_SUBMITTED = "mac_access_request.submitted"
    MAC_ACCESS_REQUEST_APPROVED = "mac_access_request.approved"
    MAC_ACCESS_REQUEST_REJECTED = "mac_access_request.rejected"

    # Details hold each changed setting's old and new value; target_id is empty.
    SYSTEM_SETTINGS_CHANGED = "system_settings.changed"

    # Someone added a Hugging Face model to the library; details hold the pinned revision.
    LANGUAGE_MODEL_ADDED = "language_model.added"
    LANGUAGE_MODEL_REMOVED = "language_model.removed"
    # Loaded by hand; details hold its Macs and memory. Unloaded: details hold the reason (by_hand, idle,
    # failed, engine_stopped); no actor when Trinity did it.
    LANGUAGE_MODEL_LOADED = "language_model.loaded"
    LANGUAGE_MODEL_UNLOADED = "language_model.unloaded"
    # details hold the owner's email and the key's expiry; revoked by someone else: details say whose it was.
    API_KEY_CREATED = "api_key.created"
    API_KEY_REVOKED = "api_key.revoked"


class AuditLogEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_email: str | None
    action: AuditAction
    target_type: AuditTargetType
    target_id: uuid.UUID | None
    target_name: str
    details: dict[str, Any]
    created_at: datetime


class AuditLogPage(BaseModel):
    """Newest first. Pass next_before as `before` to get the next, older page; it is empty on the last page."""

    entries: list[AuditLogEntryResponse]
    next_before: uuid.UUID | None
