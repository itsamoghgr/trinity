"""Business rules for instances: who may see and change which instance, quotas, expiry,
the status steps, and the background work that asks a Mac to create, start, stop or delete a VM.

Other modules call this service. They never use this module's repository or models directly.
Uses UserService, RoleService, SshKeyService, NodeService and AuditLogService; none of them uses this service.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from app.core.configuration import Settings
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError, PermissionDeniedError
from app.modules.audit_logs.schemas import AuditAction
from app.modules.audit_logs.service import AuditLogService
from app.modules.instances.models import Instance, InstanceImage
from app.modules.instances.repository import InstanceRepository
from app.modules.instances.schemas import (
    InstanceCreateRequest,
    InstanceImageResponse,
    InstanceResponse,
    InstanceStatus,
)
from app.modules.nodes.schemas import (
    CapacityRequest,
    NodeResponse,
    VirtualMachineDetails,
    VirtualMachineSpecification,
    VirtualMachineState,
)
from app.modules.nodes.service import NodeService
from app.modules.roles.schemas import PermissionKey
from app.modules.roles.service import RoleService
from app.modules.ssh_keys.service import SshKeyService
from app.modules.users.schemas import AuthenticatedUser
from app.modules.users.service import UserService

# Names of the background jobs; app/worker.py defines a job for each.
CREATE_INSTANCE_JOB = "instances.create_instance"
START_INSTANCE_JOB = "instances.start_instance"
STOP_INSTANCE_JOB = "instances.stop_instance"
DELETE_INSTANCE_JOB = "instances.delete_instance"
SCHEDULED_CHECKS_JOB = "instances.run_scheduled_checks"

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
        settings: Settings,
    ) -> None:
        self.audit_log_service = audit_log_service
        self.instance_repository = instance_repository
        self.node_service = node_service
        self.ssh_key_service = ssh_key_service
        self.user_service = user_service
        self.role_service = role_service
        self.ssh_jump_username = settings.ssh_jump_username

    # ── Reading ──────────────────────────────────────────────────────────────

    async def list_images(self) -> list[InstanceImageResponse]:
        images = await self.instance_repository.list_images(only_enabled=True)
        return [InstanceImageResponse.model_validate(image) for image in images]

    async def list_instances(self, acting_user: AuthenticatedUser, everyone: bool) -> list[InstanceResponse]:
        if everyone and not acting_user.has_permission(PermissionKey.INSTANCES_VIEW_ALL):
            raise PermissionDeniedError("Listing everyone's instances needs the instances.view_all permission.")
        instances = await self.instance_repository.list_instances(None if everyone else acting_user.id)
        nodes_by_id = {node.id: node for node in await self.node_service.list_nodes()}
        images_by_id = {image.id: image for image in await self.instance_repository.list_images(only_enabled=False)}
        return [
            self._to_response(instance, images_by_id[instance.image_id], nodes_by_id.get(instance.node_id))
            for instance in instances
        ]

    async def get_instance(self, instance_id: uuid.UUID, acting_user: AuthenticatedUser) -> InstanceResponse:
        instance = await self._get_instance_for(instance_id, acting_user, wants_to_change=False)
        return await self._to_response_with_lookups(instance)

    async def build_ssh_jump_authorized_keys(self, node_id: uuid.UUID, agent_token: str | None) -> str:
        """The authorized_keys lines for the trinity-jump account on one Mac, asked for by that Mac's sshd.

        Each owner of a running instance on this Mac gets one line per SSH key. The line only allows
        forwarding to port 22 of that person's own instances, nothing else: no shell, no other address.
        People who are disabled get no lines, so they are locked out at their next connection.
        """
        await self.node_service.authenticate_agent(node_id, agent_token)
        disabled_user_ids = await self.user_service.list_disabled_user_ids()

        ip_addresses_by_owner: dict[uuid.UUID, list[str]] = {}
        for instance in await self.instance_repository.list_instances_on_node(node_id, InstanceStatus.RUNNING.value):
            if instance.ip_address is None or instance.owner_user_id in disabled_user_ids:
                continue
            ip_addresses_by_owner.setdefault(instance.owner_user_id, []).append(str(instance.ip_address))

        lines = []
        for owner_user_id, ip_addresses in ip_addresses_by_owner.items():
            key_options = ",".join(
                ["restrict", "port-forwarding"] + [f'permitopen="{ip_address}:22"' for ip_address in ip_addresses]
            )
            for public_key in await self.ssh_key_service.get_public_keys_of_user(owner_user_id):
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
        if not await self.ssh_key_service.get_public_keys_of_user(acting_user.id):
            raise ConflictError("Add an SSH public key to your profile first, so you can log in to the instance.")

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
            },
        )
        return self._to_response(instance, image, node)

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

    # ── Background jobs (called from app/worker.py) ──────────────────────────

    async def run_create_job(self, instance_id: uuid.UUID) -> None:
        async def create(instance: Instance) -> None:
            image = await self.instance_repository.get_image_by_id(instance.image_id)
            await self.node_service.create_virtual_machine(
                instance.node_id,
                VirtualMachineSpecification(
                    name=instance.tart_vm_name,
                    image=image.tart_image,
                    username=image.default_username,
                    cpu_cores=instance.cpu_cores,
                    memory_in_gigabytes=instance.memory_in_gigabytes,
                    disk_in_gigabytes=instance.disk_in_gigabytes,
                    ssh_public_keys=await self.ssh_key_service.get_public_keys_of_user(instance.owner_user_id),
                ),
            )
            details = await self._wait_for_state(
                instance, VirtualMachineState.RUNNING, CREATE_TIMEOUT, on_progress=self._save_creation_progress
            )
            self._mark_running(instance, details)

        await self._run_job(instance_id, InstanceStatus.PENDING, InstanceStatus.CREATING, create)

    async def run_start_job(self, instance_id: uuid.UUID) -> None:
        async def start(instance: Instance) -> None:
            await self.node_service.start_virtual_machine(instance.node_id, instance.tart_vm_name)
            details = await self._wait_for_state(instance, VirtualMachineState.RUNNING, START_OR_STOP_TIMEOUT)
            self._mark_running(instance, details)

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

        instance.status = working_status.value
        instance.failure_message = None
        await self.instance_repository.save_progress()
        try:
            await work(instance)
        except Exception as error:
            instance.status = InstanceStatus.FAILED.value
            instance.failure_message = str(error)[:MAXIMUM_FAILURE_MESSAGE_LENGTH]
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
        return await self._to_response_with_lookups(instance)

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
        """Owners see and change their own instances; others need the view-all or manage-all permission.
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
        )
        if not can_see:
            raise NotFoundError("Instance not found.")
        if wants_to_change and not (is_owner or acting_user.has_permission(PermissionKey.INSTANCES_MANAGE_ALL)):
            raise NotFoundError("Instance not found.")
        return instance

    async def _to_response_with_lookups(self, instance: Instance) -> InstanceResponse:
        image = await self.instance_repository.get_image_by_id(instance.image_id)
        node = await self.node_service.get_node(instance.node_id) if instance.node_id else None
        return self._to_response(instance, image, node)

    def _to_response(
        self, instance: Instance, image: InstanceImage, node: NodeResponse | None
    ) -> InstanceResponse:
        ip_address = str(instance.ip_address) if instance.ip_address is not None else None
        ssh_command = None
        if instance.status == InstanceStatus.RUNNING and ip_address and node is not None:
            # Through the Mac (jump host) until we know whether VMs get their own address on the network.
            ssh_command = f"ssh -J {self.ssh_jump_username}@{node.public_address} {image.default_username}@{ip_address}"
        return InstanceResponse(
            id=instance.id,
            name=instance.name,
            owner_user_id=instance.owner_user_id,
            node_name=node.name if node else None,
            image_name=image.name,
            cpu_cores=instance.cpu_cores,
            memory_in_gigabytes=instance.memory_in_gigabytes,
            disk_in_gigabytes=instance.disk_in_gigabytes,
            status=InstanceStatus(instance.status),
            ip_address=ip_address,
            ssh_command=ssh_command,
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
