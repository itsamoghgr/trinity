"""Business rules for instances: who may see and change which instance, quotas, expiry,
the status steps, and the background work that asks a Mac to create, start, stop or delete a VM.

Other modules call this service. They never use this module's repository or models directly.
Uses UserService, RoleService, SshKeyService, NodeService and AuditLogService; none of them uses this service.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from app.core.errors import ConflictError, InvalidRequestError, NotFoundError, PermissionDeniedError
from app.core.logging import get_logger
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.instances.models import Instance, InstanceImage, InstanceOpenPort, InstanceShare
from app.modules.instances.repository import InstanceRepository
from app.modules.instances.schemas import (
    InstanceCreateRequest,
    InstanceImageResponse,
    InstanceOpenPortRequest,
    InstanceOpenPortResponse,
    InstanceResponse,
    InstanceShareRequest,
    InstanceShareResponse,
    InstanceSshKeyResponse,
    InstanceSshKeysRequest,
    InstanceStatus,
)
from app.modules.nodes.schemas import (
    CapacityRequest,
    InstanceNetwork,
    NodeResponse,
    VirtualMachineDetails,
    VirtualMachineSpecification,
    VirtualMachineState,
)
from app.modules.nodes.service import NodeService
from app.modules.roles.schemas import PermissionKey
from app.modules.roles.service import RoleService
from app.modules.ssh_keys.schemas import SshKeyResponse
from app.modules.ssh_keys.service import SshKeyService
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService

# Names of the background jobs; app/worker.py defines a job for each.
CREATE_INSTANCE_JOB = "instances.create_instance"
START_INSTANCE_JOB = "instances.start_instance"
STOP_INSTANCE_JOB = "instances.stop_instance"
DELETE_INSTANCE_JOB = "instances.delete_instance"
SCHEDULED_CHECKS_JOB = "instances.run_scheduled_checks"
UPDATE_SSH_KEYS_JOB = "instances.update_ssh_keys"
UPDATE_OPEN_PORTS_JOB = "instances.update_open_ports"

# The most TCP ports one instance may have open, besides ssh.
MAXIMUM_OPEN_PORTS = 20
SSH_PORT = 22

logger = get_logger(__name__)

# An expired instance in one of these is deleted once its grace period is over.
# Instances that are busy (creating, starting, stopping) are left alone and checked again next minute.
AUTOMATICALLY_DELETABLE_STATUSES = {InstanceStatus.RUNNING, InstanceStatus.STOPPED, InstanceStatus.FAILED}

# How often a background job asks the Mac whether the VM is ready, and how long it waits.
# Creating waits longer: the first VM on a Mac downloads the base image (several gigabytes).
CHECK_INTERVAL_IN_SECONDS = 3
CREATE_TIMEOUT = timedelta(minutes=30)
START_OR_STOP_TIMEOUT = timedelta(minutes=5)
MAXIMUM_FAILURE_MESSAGE_LENGTH = 1000

# A job that ran out of time marks its instance failed by itself. If an instance stays in one of these
# much longer, its job was lost (for example the worker restarted mid-way), so the checks mark it failed.
LONGEST_TIME_IN_WORKING_STATUS = {
    InstanceStatus.PENDING: CREATE_TIMEOUT,
    InstanceStatus.CREATING: CREATE_TIMEOUT,
    InstanceStatus.STARTING: START_OR_STOP_TIMEOUT,
    InstanceStatus.STOPPING: START_OR_STOP_TIMEOUT,
    InstanceStatus.DELETING: START_OR_STOP_TIMEOUT,
}
EXTRA_TIME_BEFORE_MARKING_STUCK = timedelta(minutes=10)


class InstanceService:
    def __init__(
        self,
        instance_repository: InstanceRepository,
        node_service: NodeService,
        ssh_key_service: SshKeyService,
        user_service: UserService,
        role_service: RoleService,
        audit_log_service: AuditLogService,
    ) -> None:
        self.audit_log_service = audit_log_service
        self.instance_repository = instance_repository
        self.node_service = node_service
        self.ssh_key_service = ssh_key_service
        self.user_service = user_service
        self.role_service = role_service

    # ── Reading ──────────────────────────────────────────────────────────────

    async def list_images(self) -> list[InstanceImageResponse]:
        images = await self.instance_repository.list_images(only_enabled=True)
        return [InstanceImageResponse.model_validate(image) for image in images]

    async def list_instances(self, acting_user: AuthenticatedUser, everyone: bool) -> list[InstanceResponse]:
        if everyone and not acting_user.has_permission(PermissionKey.INSTANCES_VIEW_ALL):
            raise PermissionDeniedError("Listing everyone's instances needs the instances.view_all permission.")
        if everyone:
            instances = await self.instance_repository.list_instances(None)
        else:
            instances = await self.instance_repository.list_instances(acting_user.id)
            instances += await self.instance_repository.list_instances_shared_with(acting_user.id)
        nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
        images_by_id = {image.id: image for image in await self.instance_repository.list_images(only_enabled=False)}
        shares = await self.instance_repository.list_shares([instance.id for instance in instances])
        share_counts: dict[uuid.UUID, int] = {}
        for share in shares:
            share_counts[share.instance_id] = share_counts.get(share.instance_id, 0) + 1
        chosen_keys = await self._chosen_ssh_keys_of([instance.id for instance in instances])
        open_ports: dict[uuid.UUID, list[InstanceOpenPort]] = {}
        for open_port in await self.instance_repository.list_open_ports([instance.id for instance in instances]):
            open_ports.setdefault(open_port.instance_id, []).append(open_port)
        owner_names: dict[uuid.UUID, str] = {}
        for instance in instances:
            if instance.owner_user_id not in owner_names:
                owner_names[instance.owner_user_id] = (await self.user_service.get_user(instance.owner_user_id)).full_name
        return [
            self._to_response(
                instance,
                images_by_id[instance.image_id],
                nodes_by_id.get(instance.node_id),
                owner_full_name=owner_names[instance.owner_user_id],
                is_shared_with_me=instance.owner_user_id != acting_user.id and not everyone,
                shared_with_count=share_counts.get(instance.id, 0),
                ssh_keys=chosen_keys.get(instance.id, []),
                open_ports=open_ports.get(instance.id, []),
            )
            for instance in instances
        ]

    async def get_instance(self, instance_id: uuid.UUID, acting_user: AuthenticatedUser) -> InstanceResponse:
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=False)
        return await self._to_response_with_lookups(instance, acting_user)

    async def build_ssh_jump_authorized_keys(self, node_id: uuid.UUID, agent_token: str | None) -> str:
        """The authorized_keys lines for the trinity-jump account on one Mac, asked for by that Mac's sshd.

        One line per SSH key: the keys each owner chose for their running instances on this Mac, and all keys
        of the people those instances are shared with. A line only allows forwarding to port 22 of the
        instances that key may log in to, nothing else: no shell, no other address.
        People who are disabled get no lines, so they are locked out at their next connection.
        """
        await self.node_service.authenticate_agent(node_id, agent_token)
        disabled_user_ids = await self.user_service.list_disabled_user_ids()

        running_instances = [
            instance
            for instance in await self.instance_repository.list_instances_on_node(node_id, InstanceStatus.RUNNING.value)
            if instance.ip_address is not None
        ]
        ip_addresses_by_public_key: dict[str, list[str]] = {}

        def allow(public_key: str, ip_address: str) -> None:
            ip_addresses = ip_addresses_by_public_key.setdefault(public_key, [])
            if ip_address not in ip_addresses:
                ip_addresses.append(ip_address)

        # Owners: only the keys they chose for each instance.
        ip_address_by_instance = {instance.id: str(instance.ip_address) for instance in running_instances}
        chosen_keys = await self._chosen_ssh_keys_of(list(ip_address_by_instance))
        for instance in running_instances:
            if instance.owner_user_id not in disabled_user_ids:
                for ssh_key in chosen_keys.get(instance.id, []):
                    allow(ssh_key.public_key, ip_address_by_instance[instance.id])
        # People an instance is shared with: all of their keys.
        public_keys_by_user: dict[uuid.UUID, list[str]] = {}
        for share in await self.instance_repository.list_shares(list(ip_address_by_instance)):
            if share.user_id in disabled_user_ids:
                continue
            if share.user_id not in public_keys_by_user:
                public_keys_by_user[share.user_id] = await self.ssh_key_service.get_public_keys_of_user(share.user_id)
            for public_key in public_keys_by_user[share.user_id]:
                allow(public_key, ip_address_by_instance[share.instance_id])

        lines = []
        for public_key, ip_addresses in ip_addresses_by_public_key.items():
            key_options = ",".join(
                ["restrict", "port-forwarding"] + [f'permitopen="{ip_address}:22"' for ip_address in ip_addresses]
            )
            lines.append(f"{key_options} {public_key}")
        return "".join(line + "\n" for line in lines)

    # ── Actions from the portal ──────────────────────────────────────────────

    async def create_instance(
        self, request: InstanceCreateRequest, acting_user: AuthenticatedUser
    ) -> InstanceResponse:
        image = await self.instance_repository.get_image_by_id(request.image_id)
        if image is None or not image.is_enabled:
            raise InvalidRequestError("That base image does not exist or is disabled.")
        if request.disk_in_gigabytes < image.minimum_disk_in_gigabytes:
            raise InvalidRequestError(
                f"{image.name} needs a disk of at least {image.minimum_disk_in_gigabytes} GB."
            )
        my_ssh_keys = await self.ssh_key_service.list_my_keys(acting_user.id)
        if not my_ssh_keys:
            raise ConflictError("Add an SSH public key to your profile first, so you can log in to the instance.")
        chosen_ssh_keys = self._pick_owner_keys(request.ssh_key_ids, my_ssh_keys)

        await self._ensure_within_quota(acting_user.id, request)
        role = await self.role_service.get_role(acting_user.role_id)
        node = await self.node_service.choose_and_reserve_node(
            CapacityRequest(
                cpu_cores=request.cpu_cores,
                memory_in_gigabytes=request.memory_in_gigabytes,
                disk_in_gigabytes=request.disk_in_gigabytes,
            )
        )

        instance_id = uuid.uuid7()
        now = datetime.now(UTC)
        instance = await self.instance_repository.add_instance(
            Instance(
                id=instance_id,
                name=request.name,
                owner_user_id=acting_user.id,
                node_id=node.id,
                image_id=image.id,
                cpu_cores=request.cpu_cores,
                memory_in_gigabytes=request.memory_in_gigabytes,
                disk_in_gigabytes=request.disk_in_gigabytes,
                status=InstanceStatus.PENDING.value,
                tart_vm_name=f"trinity-{instance_id}",
                expires_at=(
                    now + timedelta(days=role.instance_lifetime_in_days)
                    if role.instance_lifetime_in_days is not None
                    else None
                ),
            )
        )
        await self.instance_repository.replace_instance_ssh_keys(
            instance.id, [ssh_key.id for ssh_key in chosen_ssh_keys]
        )
        self.instance_repository.queue_job_after_commit(CREATE_INSTANCE_JOB, instance.id)
        await self.audit_log_service.record(
            acting_user,
            AuditAction.INSTANCE_CREATED,
            instance.id,
            instance.name,
            {
                "node": node.name,
                "image": image.name,
                "cpu_cores": instance.cpu_cores,
                "memory_in_gigabytes": instance.memory_in_gigabytes,
                "disk_in_gigabytes": instance.disk_in_gigabytes,
                "ssh_keys": [ssh_key.name for ssh_key in chosen_ssh_keys],
            },
        )
        return self._to_response(
            instance, image, node,
            owner_full_name=acting_user.full_name, is_shared_with_me=False, shared_with_count=0,
            ssh_keys=chosen_ssh_keys,
            open_ports=[],
        )

    async def start_instance(self, instance_id: uuid.UUID, acting_user: AuthenticatedUser) -> InstanceResponse:
        return await self._begin_action(
            instance_id, acting_user, allowed_from={InstanceStatus.STOPPED}, refuse_when_expired=True,
            new_status=InstanceStatus.STARTING, job_name=START_INSTANCE_JOB, action="start",
            audit_action=AuditAction.INSTANCE_START_REQUESTED,
        )

    async def stop_instance(self, instance_id: uuid.UUID, acting_user: AuthenticatedUser) -> InstanceResponse:
        return await self._begin_action(
            instance_id, acting_user, allowed_from={InstanceStatus.RUNNING},
            new_status=InstanceStatus.STOPPING, job_name=STOP_INSTANCE_JOB, action="stop",
            audit_action=AuditAction.INSTANCE_STOP_REQUESTED,
        )

    async def delete_instance(self, instance_id: uuid.UUID, acting_user: AuthenticatedUser) -> InstanceResponse:
        return await self._begin_action(
            instance_id, acting_user,
            allowed_from={InstanceStatus.RUNNING, InstanceStatus.STOPPED, InstanceStatus.FAILED},
            new_status=InstanceStatus.DELETING, job_name=DELETE_INSTANCE_JOB, action="delete",
            audit_action=AuditAction.INSTANCE_DELETE_REQUESTED,
        )

    # ── The owner's SSH keys ─────────────────────────────────────────────────

    async def change_ssh_keys(
        self, instance_id: uuid.UUID, request: InstanceSshKeysRequest, acting_user: AuthenticatedUser
    ) -> InstanceResponse:
        """The owner (or an admin) chooses which of the owner's keys may log in. A running VM gets them at once."""
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=True, lock=True)
        if instance.status in {InstanceStatus.DELETING, InstanceStatus.DELETED}:
            raise ConflictError("This instance is being deleted.")
        owner_ssh_keys = await self.ssh_key_service.list_my_keys(instance.owner_user_id)
        chosen_ssh_keys = self._pick_owner_keys(request.ssh_key_ids, owner_ssh_keys)
        keys_before = (await self._chosen_ssh_keys_of([instance.id])).get(instance.id, [])

        await self.instance_repository.replace_instance_ssh_keys(
            instance.id, [ssh_key.id for ssh_key in chosen_ssh_keys]
        )
        self._queue_ssh_keys_update(instance)
        changes = self.audit_log_service.describe_changes(
            {"ssh_keys": [ssh_key.name for ssh_key in keys_before]},
            {"ssh_keys": [ssh_key.name for ssh_key in chosen_ssh_keys]},
        )
        if changes:
            if instance.owner_user_id != acting_user.id:
                changes["owner_user_id"] = str(instance.owner_user_id)
            await self.audit_log_service.record(
                acting_user, AuditAction.INSTANCE_SSH_KEYS_CHANGED, instance.id, instance.name, changes
            )
        return await self._to_response_with_lookups(instance, acting_user)

    async def stop_using_ssh_key(self, owner_user_id: uuid.UUID, ssh_key_id: uuid.UUID) -> None:
        """Before a person deletes one of their keys: take it off their instances, running ones at once."""
        for instance_id in await self.instance_repository.remove_ssh_key_from_instances(owner_user_id, ssh_key_id):
            instance = await self.instance_repository.get_instance_by_id(instance_id)
            if instance is not None:
                self._queue_ssh_keys_update(instance)

    @staticmethod
    def _pick_owner_keys(
        requested_ssh_key_ids: list[uuid.UUID] | None, owner_ssh_keys: list[SshKeyResponse]
    ) -> list[SshKeyResponse]:
        """The owner's keys that were asked for (all of them when none were named), in the owner's order."""
        if requested_ssh_key_ids is None:
            return owner_ssh_keys
        owner_ssh_key_ids = {ssh_key.id for ssh_key in owner_ssh_keys}
        if any(ssh_key_id not in owner_ssh_key_ids for ssh_key_id in requested_ssh_key_ids):
            raise InvalidRequestError("Only the owner's own SSH keys can be chosen. Reload the page and try again.")
        chosen_ssh_keys = [ssh_key for ssh_key in owner_ssh_keys if ssh_key.id in set(requested_ssh_key_ids)]
        if not chosen_ssh_keys:
            raise InvalidRequestError("Choose at least one SSH key, so the owner can log in.")
        return chosen_ssh_keys

    async def _chosen_ssh_keys_of(self, instance_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[SshKeyResponse]]:
        """For each instance, the owner's keys chosen for it, oldest key first."""
        chosen_rows = await self.instance_repository.list_instance_ssh_keys(instance_ids)
        instance_ids_by_key: dict[uuid.UUID, list[uuid.UUID]] = {}
        for chosen_row in chosen_rows:
            instance_ids_by_key.setdefault(chosen_row.ssh_key_id, []).append(chosen_row.instance_id)
        chosen_keys: dict[uuid.UUID, list[SshKeyResponse]] = {}
        for ssh_key in await self.ssh_key_service.list_keys_by_ids(list(instance_ids_by_key)):
            for instance_id in instance_ids_by_key[ssh_key.id]:
                chosen_keys.setdefault(instance_id, []).append(ssh_key)
        return chosen_keys

    # ── Ports in the firewall of a bridged instance ──────────────────────────

    async def open_port(
        self, instance_id: uuid.UUID, request: InstanceOpenPortRequest, acting_user: AuthenticatedUser
    ) -> InstanceResponse:
        """The owner (or an admin) opens a TCP port, so anyone on the office network can reach what runs there.
        A running instance's firewall changes within seconds; a stopped one gets it when it starts."""
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=True, lock=True)
        await self._ensure_ports_can_change(instance)
        if request.port == SSH_PORT:
            raise InvalidRequestError("ssh (port 22) is always open.")
        if len(await self.instance_repository.list_open_ports([instance.id])) >= MAXIMUM_OPEN_PORTS:
            raise ConflictError(f"At most {MAXIMUM_OPEN_PORTS} ports can be open. Close one first.")
        if await self.instance_repository.get_open_port(instance.id, request.port) is not None:
            raise ConflictError(f"Port {request.port} is already open.")

        open_port = await self.instance_repository.add_open_port(
            InstanceOpenPort(instance_id=instance.id, port=request.port, name=request.name or None)
        )
        self._queue_open_ports_update(instance)
        await self.audit_log_service.record(
            acting_user, AuditAction.INSTANCE_PORT_OPENED, instance.id, instance.name,
            {"port": open_port.port, "name": open_port.name},
        )
        return await self._to_response_with_lookups(instance, acting_user)

    async def close_port(self, instance_id: uuid.UUID, port: int, acting_user: AuthenticatedUser) -> InstanceResponse:
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=True, lock=True)
        open_port = await self.instance_repository.get_open_port(instance.id, port)
        if open_port is None:
            raise NotFoundError(f"Port {port} is not open.")
        details = {"port": open_port.port, "name": open_port.name}
        await self.instance_repository.delete_open_port(open_port)
        self._queue_open_ports_update(instance)
        await self.audit_log_service.record(
            acting_user, AuditAction.INSTANCE_PORT_CLOSED, instance.id, instance.name, details
        )
        return await self._to_response_with_lookups(instance, acting_user)

    async def _ensure_ports_can_change(self, instance: Instance) -> None:
        if instance.status in {InstanceStatus.DELETING, InstanceStatus.DELETED}:
            raise ConflictError("This instance is being deleted.")
        node = await self.node_service.get_node(instance.node_id) if instance.node_id else None
        if node is None or node.instance_network != InstanceNetwork.BRIDGED:
            raise ConflictError(
                "This instance is on a private network inside its Mac, so only that Mac can reach it: "
                "there is no firewall port to open."
            )

    def _queue_open_ports_update(self, instance: Instance) -> None:
        # A running VM's firewall changes straight away; a stopped one gets the ports when it starts.
        if instance.status == InstanceStatus.RUNNING:
            self.instance_repository.queue_job_after_commit(UPDATE_OPEN_PORTS_JOB, instance.id)

    async def _send_open_ports_without_failing(self, instance: Instance, only_when_any: bool = False) -> None:
        """To a bridged VM only: a private one has no firewall of its own. The VM works even if this fails;
        the next port change, or start, retries."""
        try:
            node = await self.node_service.get_node(instance.node_id)
            if node.instance_network != InstanceNetwork.BRIDGED:
                return
            ports = [open_port.port for open_port in await self.instance_repository.list_open_ports([instance.id])]
            if only_when_any and not ports:
                return
            await self.node_service.replace_virtual_machine_open_ports(instance.node_id, instance.tart_vm_name, ports)
        except Exception:
            logger.exception(
                "instance.open_ports_update_failed", instance_id=str(instance.id), virtual_machine=instance.tart_vm_name
            )

    # ── A Mac that is gone for good ──────────────────────────────────────────

    async def remove_instances_of_silent_node(self, node_id: uuid.UUID, acting_user: AuthenticatedUser) -> None:
        """An admin gives up on a Mac that stopped reporting: its instances are marked deleted without asking it,
        their space on it is released (so the Mac can be removed) and their owners' quota is free again.
        If the Mac ever comes back, its VMs are still on its disk; Trinity no longer knows them."""
        node = await self.node_service.ensure_node_is_silent(node_id)
        now = datetime.now(UTC)
        for instance in await self.instance_repository.list_instances_on_node_for_update(node_id):
            instance.status = InstanceStatus.DELETED.value
            instance.deleted_at = now
            instance.ip_address = None
            instance.creation_step = None
            instance.download_percent = None
            instance.failure_message = f"Removed together with its Mac {node.name}, which stopped reporting."
            await self.instance_repository.save_instance(instance)
            await self.node_service.release_capacity(
                node_id,
                CapacityRequest(
                    cpu_cores=instance.cpu_cores,
                    memory_in_gigabytes=instance.memory_in_gigabytes,
                    disk_in_gigabytes=instance.disk_in_gigabytes,
                ),
            )
            await self.audit_log_service.record(
                acting_user, AuditAction.INSTANCE_REMOVED_WITH_MAC, instance.id, instance.name,
                {"node": node.name, "owner_user_id": str(instance.owner_user_id)},
            )

    # ── Sharing ──────────────────────────────────────────────────────────────

    async def list_shares(self, instance_id: uuid.UUID, acting_user: AuthenticatedUser) -> list[InstanceShareResponse]:
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=False)
        return [await self._to_share_response(share) for share in await self.instance_repository.list_shares([instance.id])]

    async def share_instance(
        self, instance_id: uuid.UUID, request: InstanceShareRequest, acting_user: AuthenticatedUser
    ) -> InstanceShareResponse:
        """The owner lets a co-worker log in over SSH. Only the owner (or an admin) can start, stop or delete it."""
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=True, lock=True)
        if instance.status in {InstanceStatus.DELETING, InstanceStatus.DELETED}:
            raise ConflictError("This instance is being deleted.")
        person = await self.user_service.find_active_user_by_email(request.email)
        if person is None:
            raise NotFoundError(f"No active Trinity user has the email {request.email}.")
        if person.id == instance.owner_user_id:
            raise InvalidRequestError("That is the owner of this instance.")
        if await self.instance_repository.get_share(instance.id, person.id) is not None:
            raise ConflictError(f"This instance is already shared with {person.full_name}.")
        if not await self.ssh_key_service.get_public_keys_of_user(person.id):
            raise ConflictError(
                f"{person.full_name} has no SSH key yet. Ask them to add one in Settings › SSH keys, then share again."
            )

        share = await self.instance_repository.add_share(
            InstanceShare(instance_id=instance.id, user_id=person.id, shared_by_user_id=acting_user.id)
        )
        self._queue_ssh_keys_update(instance)
        await self.audit_log_service.record(
            acting_user, AuditAction.INSTANCE_SHARED, instance.id, instance.name,
            {"shared_with_user_id": str(person.id), "shared_with_email": person.email},
        )
        return InstanceShareResponse(
            user_id=person.id, full_name=person.full_name, email=person.email, created_at=share.created_at
        )

    async def unshare_instance(
        self, instance_id: uuid.UUID, user_id: uuid.UUID, acting_user: AuthenticatedUser
    ) -> None:
        """The owner (or an admin) takes someone's access away; a person can also remove themselves."""
        is_leaving = user_id == acting_user.id
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=not is_leaving, lock=True)
        share = await self.instance_repository.get_share(instance.id, user_id)
        if share is None:
            raise NotFoundError("This instance is not shared with that person.")
        person = await self.user_service.get_user(user_id)
        await self.instance_repository.delete_share(share)
        self._queue_ssh_keys_update(instance)
        await self.audit_log_service.record(
            acting_user, AuditAction.INSTANCE_UNSHARED, instance.id, instance.name,
            {"shared_with_user_id": str(person.id), "shared_with_email": person.email},
        )

    def _queue_ssh_keys_update(self, instance: Instance) -> None:
        # A running VM gets the new keys straight away; a stopped one gets them when it starts,
        # and one being created gets them when creating finishes.
        if instance.status == InstanceStatus.RUNNING:
            self.instance_repository.queue_job_after_commit(UPDATE_SSH_KEYS_JOB, instance.id)

    async def _to_share_response(self, share: InstanceShare) -> InstanceShareResponse:
        person = await self.user_service.get_user(share.user_id)
        return InstanceShareResponse(
            user_id=person.id, full_name=person.full_name, email=person.email, created_at=share.created_at
        )

    async def _keys_that_may_log_in(self, instance: Instance) -> list[str]:
        """The keys the owner chose, and all keys of the people the instance is shared with
        (disabled people excluded)."""
        disabled_user_ids = await self.user_service.list_disabled_user_ids()
        keys: list[str] = []
        if instance.owner_user_id not in disabled_user_ids:
            chosen_keys = (await self._chosen_ssh_keys_of([instance.id])).get(instance.id, [])
            keys += [ssh_key.public_key for ssh_key in chosen_keys]
        for share in await self.instance_repository.list_shares([instance.id]):
            if share.user_id not in disabled_user_ids:
                keys += await self.ssh_key_service.get_public_keys_of_user(share.user_id)
        return keys

    async def _send_ssh_keys(self, instance: Instance, image: InstanceImage) -> None:
        # Sent even when empty, so a deleted key is taken out of the VM even if it was the last one.
        keys = await self._keys_that_may_log_in(instance)
        await self.node_service.replace_virtual_machine_ssh_keys(
            instance.node_id, instance.tart_vm_name, image.default_username, keys
        )

    async def _send_ssh_keys_without_failing(self, instance: Instance) -> None:
        """After start or create: the VM works even if this fails; the next key or share change, or start, retries."""
        try:
            await self._send_ssh_keys(instance, await self.instance_repository.get_image_by_id(instance.image_id))
        except Exception:
            logger.exception(
                "instance.ssh_keys_update_failed", instance_id=str(instance.id), virtual_machine=instance.tart_vm_name
            )

    # ── Background jobs (called from app/worker.py) ──────────────────────────

    async def run_update_ssh_keys_job(self, instance_id: uuid.UUID) -> None:
        instance = await self.instance_repository.get_instance_by_id(instance_id)
        if instance is None or instance.status != InstanceStatus.RUNNING:
            return  # not running: it gets the keys when it starts
        await self._send_ssh_keys_without_failing(instance)


    async def run_update_open_ports_job(self, instance_id: uuid.UUID) -> None:
        instance = await self.instance_repository.get_instance_by_id(instance_id)
        if instance is None or instance.status != InstanceStatus.RUNNING:
            return  # not running: it gets the ports when it starts
        await self._send_open_ports_without_failing(instance)

    async def run_create_job(self, instance_id: uuid.UUID) -> None:
        async def create(instance: Instance) -> None:
            image = await self.instance_repository.get_image_by_id(instance.image_id)
            keys_sent = await self._keys_that_may_log_in(instance)
            await self.node_service.create_virtual_machine(
                instance.node_id,
                VirtualMachineSpecification(
                    name=instance.tart_vm_name,
                    image=image.tart_image,
                    username=image.default_username,
                    cpu_cores=instance.cpu_cores,
                    memory_in_gigabytes=instance.memory_in_gigabytes,
                    disk_in_gigabytes=instance.disk_in_gigabytes,
                    ssh_public_keys=keys_sent,
                ),
            )
            details = await self._wait_for_state(
                instance, VirtualMachineState.RUNNING, CREATE_TIMEOUT, on_progress=self._save_creation_progress
            )
            self._mark_running(instance, details)
            # Shared or unshared while it was being created: send the keys as they are now.
            if await self._keys_that_may_log_in(instance) != keys_sent:
                await self._send_ssh_keys_without_failing(instance)
            # Ports opened while it was being created.
            await self._send_open_ports_without_failing(instance, only_when_any=True)

        await self._run_job(instance_id, InstanceStatus.PENDING, InstanceStatus.CREATING, create)

    async def run_start_job(self, instance_id: uuid.UUID) -> None:
        async def start(instance: Instance) -> None:
            await self.node_service.start_virtual_machine(instance.node_id, instance.tart_vm_name)
            details = await self._wait_for_state(instance, VirtualMachineState.RUNNING, START_OR_STOP_TIMEOUT)
            self._mark_running(instance, details)
            # Sharing, keys or ports may have changed while it was stopped.
            await self._send_ssh_keys_without_failing(instance)
            await self._send_open_ports_without_failing(instance)

        await self._run_job(instance_id, InstanceStatus.STARTING, InstanceStatus.STARTING, start)

    async def run_stop_job(self, instance_id: uuid.UUID) -> None:
        async def stop(instance: Instance) -> None:
            await self.node_service.stop_virtual_machine(instance.node_id, instance.tart_vm_name)
            await self._wait_for_state(instance, VirtualMachineState.STOPPED, START_OR_STOP_TIMEOUT)
            instance.status = InstanceStatus.STOPPED.value
            instance.ip_address = None
            instance.last_stopped_at = datetime.now(UTC)

        await self._run_job(instance_id, InstanceStatus.STOPPING, InstanceStatus.STOPPING, stop)

    async def run_delete_job(self, instance_id: uuid.UUID) -> None:
        async def delete(instance: Instance) -> None:
            if instance.node_id is not None:
                await self.node_service.delete_virtual_machine(instance.node_id, instance.tart_vm_name)
                await self.node_service.release_capacity(
                    instance.node_id,
                    CapacityRequest(
                        cpu_cores=instance.cpu_cores,
                        memory_in_gigabytes=instance.memory_in_gigabytes,
                        disk_in_gigabytes=instance.disk_in_gigabytes,
                    ),
                )
            instance.status = InstanceStatus.DELETED.value
            instance.ip_address = None
            instance.deleted_at = datetime.now(UTC)

        await self._run_job(instance_id, InstanceStatus.DELETING, InstanceStatus.DELETING, delete)

    # ── Scheduled checks (every minute, from app/worker.py) ──────────────────

    async def run_scheduled_checks(self) -> None:
        """Stops expired instances, deletes them after the role's grace period, and stops instances of disabled users.

        Each change is recorded in the audit log as done by Trinity, with the reason.
        """
        now = datetime.now(UTC)
        disabled_user_ids = await self.user_service.list_disabled_user_ids()
        grace_periods_by_owner: dict[uuid.UUID, timedelta] = {}

        for listed_instance in await self.instance_repository.list_instances(None):
            if self._is_stuck(listed_instance, now):
                await self._mark_stuck_instance_failed(listed_instance.id, now)
                continue
            if not (self._has_expired(listed_instance, now) or listed_instance.owner_user_id in disabled_user_ids):
                continue
            # Lock and read again, so a person's action at the same moment is not overwritten.
            instance = await self.instance_repository.get_instance_by_id_for_update(listed_instance.id)
            if instance is None:
                continue

            if self._has_expired(instance, now):
                if instance.owner_user_id not in grace_periods_by_owner:
                    grace_periods_by_owner[instance.owner_user_id] = await self._grace_period_of_owner(
                        instance.owner_user_id
                    )
                deletion_time = instance.expires_at + grace_periods_by_owner[instance.owner_user_id]
                if now >= deletion_time and instance.status in AUTOMATICALLY_DELETABLE_STATUSES:
                    await self._begin_automatic_action(
                        instance, InstanceStatus.DELETING, DELETE_INSTANCE_JOB,
                        AuditAction.INSTANCE_AUTOMATICALLY_DELETED, reason="expired",
                    )
                    continue
                if instance.status == InstanceStatus.RUNNING:
                    await self._begin_automatic_action(
                        instance, InstanceStatus.STOPPING, STOP_INSTANCE_JOB,
                        AuditAction.INSTANCE_AUTOMATICALLY_STOPPED, reason="expired",
                    )
                    continue

            if instance.owner_user_id in disabled_user_ids and instance.status == InstanceStatus.RUNNING:
                await self._begin_automatic_action(
                    instance, InstanceStatus.STOPPING, STOP_INSTANCE_JOB,
                    AuditAction.INSTANCE_AUTOMATICALLY_STOPPED, reason="owner disabled",
                )

    async def _begin_automatic_action(
        self,
        instance: Instance,
        new_status: InstanceStatus,
        job_name: str,
        audit_action: AuditAction,
        reason: str,
    ) -> None:
        instance.status = new_status.value
        await self.instance_repository.save_instance(instance)
        self.instance_repository.queue_job_after_commit(job_name, instance.id)
        await self.audit_log_service.record(
            None, audit_action, instance.id, instance.name,
            {"reason": reason, "owner_user_id": str(instance.owner_user_id)},
        )

    async def _grace_period_of_owner(self, owner_user_id: uuid.UUID) -> timedelta:
        owner = await self.user_service.get_user(owner_user_id)
        role = await self.role_service.get_role(owner.role_id)
        return timedelta(days=role.deletion_grace_period_in_days)

    @staticmethod
    def _is_stuck(instance: Instance, now: datetime) -> bool:
        longest_time = LONGEST_TIME_IN_WORKING_STATUS.get(InstanceStatus(instance.status))
        return longest_time is not None and now - instance.status_changed_at > longest_time + EXTRA_TIME_BEFORE_MARKING_STUCK

    async def _mark_stuck_instance_failed(self, instance_id: uuid.UUID, now: datetime) -> None:
        # Lock and read again: the job may have finished in the meantime.
        instance = await self.instance_repository.get_instance_by_id_for_update(instance_id)
        if instance is None or not self._is_stuck(instance, now):
            return
        stuck_status = instance.status
        instance.status = InstanceStatus.FAILED.value
        instance.failure_message = (
            f"Trinity lost track of this instance while it was {stuck_status} (for example, it restarted). "
            "Delete it and create a new one."
        )
        instance.creation_step = None
        instance.download_percent = None
        await self.instance_repository.save_instance(instance)
        await self.audit_log_service.record(
            None, AuditAction.INSTANCE_AUTOMATICALLY_FAILED, instance.id, instance.name,
            {"reason": f"stuck while {stuck_status}", "owner_user_id": str(instance.owner_user_id)},
        )

    @staticmethod
    def _has_expired(instance: Instance, now: datetime) -> bool:
        return instance.expires_at is not None and instance.expires_at <= now

    # ── Rules shared by the methods above ────────────────────────────────────

    async def _run_job(
        self,
        instance_id: uuid.UUID,
        expected_status: InstanceStatus,
        working_status: InstanceStatus,
        work: Callable[[Instance], Awaitable[None]],
    ) -> None:
        """Every job: check the instance is in the expected step, show progress, do the work,
        and if anything goes wrong mark the instance failed with the reason."""
        instance = await self.instance_repository.get_instance_by_id(instance_id)
        if instance is None or instance.status != expected_status:
            return  # already handled, or changed by someone else in the meantime

        log = logger.bind(
            instance_id=str(instance.id), virtual_machine=instance.tart_vm_name, node_id=str(instance.node_id)
        )
        log.info("instance.job_started", status=working_status.value)
        instance.status = working_status.value
        instance.failure_message = None
        await self.instance_repository.save_progress()
        try:
            await work(instance)
        except Exception as error:
            log.exception("instance.job_failed", status=working_status.value)
            instance.status = InstanceStatus.FAILED.value
            instance.failure_message = str(error)[:MAXIMUM_FAILURE_MESSAGE_LENGTH]
        else:
            log.info("instance.job_finished", status=instance.status)
        await self.instance_repository.save_progress()

    async def _wait_for_state(
        self,
        instance: Instance,
        wanted_state: VirtualMachineState,
        timeout: timedelta,
        on_progress: Callable[[Instance, VirtualMachineDetails], Awaitable[None]] | None = None,
    ) -> VirtualMachineDetails:
        give_up_at = datetime.now(UTC) + timeout
        while True:
            details = await self.node_service.get_virtual_machine(instance.node_id, instance.tart_vm_name)
            if on_progress is not None and details.state == VirtualMachineState.CREATING:
                await on_progress(instance, details)
            if details.state == wanted_state and (wanted_state != VirtualMachineState.RUNNING or details.ip_address):
                return details
            if details.state in {VirtualMachineState.FAILED, VirtualMachineState.NOT_FOUND}:
                raise RuntimeError(details.error_message or f"The VM is {details.state.value} on the Mac.")
            if datetime.now(UTC) > give_up_at:
                raise RuntimeError(f"Gave up waiting for the VM to be {wanted_state.value} after {timeout}.")
            await asyncio.sleep(CHECK_INTERVAL_IN_SECONDS)

    async def _save_creation_progress(self, instance: Instance, details: VirtualMachineDetails) -> None:
        """Saves the node-agent's current step and download percentage, only when they changed."""
        creation_step = details.creation_step.value if details.creation_step else None
        if (instance.creation_step, instance.download_percent) == (creation_step, details.download_percent):
            return
        instance.creation_step = creation_step
        instance.download_percent = details.download_percent
        await self.instance_repository.save_progress()

    @staticmethod
    def _mark_running(instance: Instance, details: VirtualMachineDetails) -> None:
        instance.status = InstanceStatus.RUNNING.value
        instance.ip_address = details.ip_address
        instance.last_started_at = datetime.now(UTC)
        instance.creation_step = None
        instance.download_percent = None

    async def _begin_action(
        self,
        instance_id: uuid.UUID,
        acting_user: AuthenticatedUser,
        allowed_from: set[InstanceStatus],
        new_status: InstanceStatus,
        job_name: str,
        action: str,
        audit_action: AuditAction,
        refuse_when_expired: bool = False,
    ) -> InstanceResponse:
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=True, lock=True)
        if instance.status not in allowed_from:
            raise ConflictError(f"Cannot {action} an instance that is {instance.status}.")
        if refuse_when_expired and self._has_expired(instance, datetime.now(UTC)):
            raise ConflictError(
                "This instance has expired, so it cannot be started again. "
                "It is deleted after the grace period; copy off anything you need from its disk now."
            )
        instance.status = new_status.value
        await self.instance_repository.save_instance(instance)
        self.instance_repository.queue_job_after_commit(job_name, instance.id)
        # When an admin acts on someone else's instance, the log says whose it was.
        details = {} if instance.owner_user_id == acting_user.id else {"owner_user_id": str(instance.owner_user_id)}
        await self.audit_log_service.record(acting_user, audit_action, instance.id, instance.name, details)
        return await self._to_response_with_lookups(instance, acting_user)

    async def _ensure_within_quota(self, user_id: uuid.UUID, request: InstanceCreateRequest) -> None:
        quota = (await self.user_service.get_quota(user_id)).effective
        usage = await self.instance_repository.get_usage_of_owner(user_id)
        checks = [
            ("instances", usage.number_of_instances + 1, quota.maximum_instances),
            ("CPU cores", usage.cpu_cores + request.cpu_cores, quota.maximum_cpu_cores),
            ("GB of memory", usage.memory_in_gigabytes + request.memory_in_gigabytes, quota.maximum_memory_in_gigabytes),
            ("GB of disk", usage.disk_in_gigabytes + request.disk_in_gigabytes, quota.maximum_disk_in_gigabytes),
        ]
        for resource_name, total_after_creating, maximum in checks:
            # Empty means no limit; the Macs' free capacity still applies when placing the instance.
            if maximum is not None and total_after_creating > maximum:
                raise ConflictError(
                    f"This would bring you to {total_after_creating} {resource_name}; your limit is {maximum}. "
                    "Delete an instance, choose a smaller size, or ask an admin to raise your quota."
                )

    async def _get_instance_for(
        self, instance_id: uuid.UUID, acting_user: AuthenticatedUser, wants_to_change: bool, lock: bool = False
    ) -> Instance:
        """Owners see and change their own instances; people it is shared with can see it (not change it);
        others need the view-all or manage-all permission.
        Instances someone may not see are reported as not found, so their existence is not revealed."""
        if lock:
            instance = await self.instance_repository.get_instance_by_id_for_update(instance_id)
        else:
            instance = await self.instance_repository.get_instance_by_id(instance_id)
        if instance is None or instance.deleted_at is not None:
            raise NotFoundError("Instance not found.")

        is_owner = instance.owner_user_id == acting_user.id
        can_see = (
            is_owner
            or acting_user.has_permission(PermissionKey.INSTANCES_VIEW_ALL)
            or acting_user.has_permission(PermissionKey.INSTANCES_MANAGE_ALL)
            or await self.instance_repository.get_share(instance.id, acting_user.id) is not None
        )
        if not can_see:
            raise NotFoundError("Instance not found.")
        if wants_to_change and not (is_owner or acting_user.has_permission(PermissionKey.INSTANCES_MANAGE_ALL)):
            raise NotFoundError("Instance not found.")
        return instance

    async def _to_response_with_lookups(self, instance: Instance, acting_user: AuthenticatedUser) -> InstanceResponse:
        image = await self.instance_repository.get_image_by_id(instance.image_id)
        node = await self.node_service.get_node(instance.node_id) if instance.node_id else None
        owner = await self.user_service.get_user(instance.owner_user_id)
        return self._to_response(
            instance, image, node,
            owner_full_name=owner.full_name,
            is_shared_with_me=await self.instance_repository.get_share(instance.id, acting_user.id) is not None,
            shared_with_count=len(await self.instance_repository.list_shares([instance.id])),
            ssh_keys=(await self._chosen_ssh_keys_of([instance.id])).get(instance.id, []),
            open_ports=await self.instance_repository.list_open_ports([instance.id]),
        )

    def _to_response(
        self,
        instance: Instance,
        image: InstanceImage,
        node: NodeResponse | None,
        owner_full_name: str,
        is_shared_with_me: bool,
        shared_with_count: int,
        ssh_keys: list[SshKeyResponse],
        open_ports: list[InstanceOpenPort],
    ) -> InstanceResponse:
        ip_address = str(instance.ip_address) if instance.ip_address is not None else None
        ssh_command = ssh_username = None
        if instance.status == InstanceStatus.RUNNING and ip_address and node is not None:
            # Bridged: from any computer on the office network. Private: only from the Mac it runs on
            # (instance_network tells the portal which). The trinity-jump account is not offered.
            ssh_username = image.default_username
            ssh_command = f"ssh {ssh_username}@{ip_address}"
        return InstanceResponse(
            id=instance.id,
            name=instance.name,
            owner_user_id=instance.owner_user_id,
            owner_full_name=owner_full_name,
            is_shared_with_me=is_shared_with_me,
            shared_with_count=shared_with_count,
            ssh_keys=[
                InstanceSshKeyResponse(id=ssh_key.id, name=ssh_key.name, fingerprint=ssh_key.fingerprint)
                for ssh_key in ssh_keys
            ],
            node_name=node.name if node else None,
            instance_network=node.instance_network if node else None,
            open_ports=[InstanceOpenPortResponse.model_validate(open_port) for open_port in open_ports],
            image_name=image.name,
            cpu_cores=instance.cpu_cores,
            memory_in_gigabytes=instance.memory_in_gigabytes,
            disk_in_gigabytes=instance.disk_in_gigabytes,
            status=InstanceStatus(instance.status),
            ip_address=ip_address,
            ssh_command=ssh_command,
            ssh_username=ssh_username,
            failure_message=instance.failure_message,
            creation_step=instance.creation_step,
            download_percent=instance.download_percent,
            status_changed_at=instance.status_changed_at,
            expires_at=instance.expires_at,
            last_started_at=instance.last_started_at,
            last_stopped_at=instance.last_stopped_at,
            created_at=instance.created_at,
            updated_at=instance.updated_at,
        )
