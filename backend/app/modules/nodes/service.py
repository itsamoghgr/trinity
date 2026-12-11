"""Business rules for nodes: registering Macs, heartbeats, free capacity, choosing a Mac,
and asking a Mac's node-agent to create, start, stop or delete a VM.

Other modules call this service. They never use this module's repository or models directly.
Changes are recorded with AuditLogService, which depends on no other module.
"""

import hashlib
import hmac
import ipaddress
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from app.core.errors import AuthenticationError, ConflictError, InvalidRequestError, NotFoundError
from app.modules.audit_logs.schemas import AuditAction, AuditActor
from app.modules.audit_logs.service import AuditLogService
from app.modules.nodes.models import Node, NodeJoinCode
from app.modules.nodes.repository import NodeRepository
from app.modules.nodes.schemas import (
    BackupCopyDestination,
    BackupCopyPlan,
    BackupCopySender,
    BackupCopySettingsRequest,
    CapacityRequest,
    HeartbeatRequest,
    InferenceEngineAnswer,
    InferenceEngineState,
    InferenceEngineStatus,
    InstanceNetwork,
    NodeJoinCodeResponse,
    NodeJoinRequest,
    NodeRegistrationRequest,
    NodeRegistrationResponse,
    NodeResponse,
    NodeStatus,
    NodeUpdateRequest,
    VirtualMachineDetails,
    VirtualMachineSpecification,
    VirtualMachineState,
    is_only_reachable_from_the_mac_itself,
)

# Agents send a heartbeat every 30 seconds; after 3 missed ones the Mac counts as offline.
HEARTBEAT_TIMEOUT = timedelta(seconds=90)


class NodeService:
    def __init__(self, node_repository: NodeRepository, audit_log_service: AuditLogService) -> None:
        self.node_repository = node_repository
        self.audit_log_service = audit_log_service

    # ── Managing nodes ───────────────────────────────────────────────────────

    async def register_node(self, request: NodeRegistrationRequest, actor: AuditActor) -> NodeRegistrationResponse:
        """An admin adds a Mac by hand in the portal."""
        return await self._add_node(request, actor, AuditAction.NODE_REGISTERED)

    async def join_node(self, request: NodeJoinRequest, first_join_code: str) -> NodeRegistrationResponse:
        """A Mac adds itself (setup-mac.sh node). The join code stands in for an admin's login."""
        join_code = await self._get_or_create_join_code(first_join_code)
        if not secrets.compare_digest(join_code.code, request.join_code.strip()):
            raise AuthenticationError("Wrong join code. Copy it again from Admin › Macs › Add Mac.")
        return await self._add_node(request, None, AuditAction.NODE_JOINED)

    async def get_join_code(self, first_join_code: str) -> NodeJoinCodeResponse:
        join_code = await self._get_or_create_join_code(first_join_code)
        return NodeJoinCodeResponse(code=join_code.code, created_at=join_code.created_at)

    async def replace_join_code(self, first_join_code: str, actor: AuditActor) -> NodeJoinCodeResponse:
        """A new code; the old one stops working. Macs that already joined are not affected."""
        join_code = await self._get_or_create_join_code(first_join_code)
        join_code.code = self._new_join_code()
        join_code.created_at = datetime.now(UTC)
        saved_join_code = await self.node_repository.save_join_code(join_code)
        # The code is a secret, so it is never written to the log.
        await self.audit_log_service.record(actor, AuditAction.NODE_JOIN_CODE_REPLACED, None, "join code")
        return NodeJoinCodeResponse(code=saved_join_code.code, created_at=saved_join_code.created_at)

    async def _add_node(
        self, request: NodeRegistrationRequest, actor: AuditActor | None, action: AuditAction
    ) -> NodeRegistrationResponse:
        agent_token = secrets.token_urlsafe(32)
        node = await self.node_repository.add_node(
            Node(
                name=request.name,
                agent_url=str(request.agent_url).rstrip("/"),
                agent_token=agent_token,
                public_address=request.public_address,
                status=NodeStatus.OFFLINE.value,
                reserved_cpu_cores=request.reserved_cpu_cores,
                reserved_memory_in_gigabytes=request.reserved_memory_in_gigabytes,
                reserved_disk_in_gigabytes=request.reserved_disk_in_gigabytes,
            )
        )
        # The agent token is a secret, so it is never written to the log.
        await self.audit_log_service.record(
            actor, action, node.id, node.name,
            {"agent_url": node.agent_url, "public_address": node.public_address},
        )
        return NodeRegistrationResponse(node=self._to_response(node), agent_token=agent_token)

    async def list_nodes(self) -> list[NodeResponse]:
        return [self._to_response(node) for node in await self.node_repository.list_nodes()]

    async def get_node(self, node_id: uuid.UUID) -> NodeResponse:
        return self._to_response(await self._get_node_or_raise(node_id))

    async def update_node(self, node_id: uuid.UUID, request: NodeUpdateRequest, actor: AuditActor) -> NodeResponse:
        node = await self._get_node_or_raise(node_id)
        changes = request.model_dump(exclude_unset=True, exclude_none=True)
        values_before = {field_name: getattr(node, field_name) for field_name in changes}

        new_status = changes.pop("status", None)
        if new_status == NodeStatus.OFFLINE:
            raise InvalidRequestError("A node becomes offline by itself when heartbeats stop.")
        if new_status is not None:
            node.status = new_status.value
        if "agent_url" in changes:
            changes["agent_url"] = str(changes["agent_url"]).rstrip("/")
        for field_name, value in changes.items():
            setattr(node, field_name, value)

        saved_node = await self.node_repository.save_node(node)
        values_after = {field_name: getattr(saved_node, field_name) for field_name in values_before}
        described_changes = self.audit_log_service.describe_changes(values_before, values_after)
        if described_changes:
            await self.audit_log_service.record(
                actor, AuditAction.NODE_UPDATED, saved_node.id, saved_node.name, described_changes
            )
        return self._to_response(saved_node)

    async def restart_inference_engine(self, node_id: uuid.UUID, actor: AuditActor) -> NodeResponse:
        """Asks the Mac's node-agent to restart exo, for example after it stopped answering.
        Every model loaded on it is unloaded, and models spread across Macs stop on the others too."""
        node = await self._get_node_or_raise(node_id)
        if not node.runs_language_models:
            raise ConflictError(f"{node.name} does not run language models. Switch them on first.")
        if not self._has_recent_heartbeat(node):
            raise ConflictError(f"{node.name} is not reporting, so exo cannot be restarted on it now.")
        await self.node_repository.restart_inference_engine(node)
        await self.audit_log_service.record(actor, AuditAction.NODE_INFERENCE_ENGINE_RESTARTED, node.id, node.name)
        return self._to_response(node)

    async def ensure_node_is_silent(self, node_id: uuid.UUID) -> NodeResponse:
        """Before giving up on a Mac's instances: refuses while the Mac still reports, so it is really gone."""
        node = await self._get_node_or_raise(node_id)
        if self._has_recent_heartbeat(node):
            raise ConflictError(
                f"{node.name} is still reporting, so its instances can be deleted the normal way. "
                "Only a Mac that stopped reporting can be removed together with its instances."
            )
        return self._to_response(node)

    async def remove_node(self, node_id: uuid.UUID, actor: AuditActor) -> None:
        """Removes a Mac from Trinity. Only an empty one: its instances must be deleted first.

        Space given to instances is released when they are deleted, so any space still given out
        means the Mac still holds instances. Deleted instances keep their history without the Mac.
        """
        node = await self._get_node_or_raise(node_id)
        if node.language_model_memory_in_gigabytes:
            raise ConflictError(
                f"{node.name} has language models loaded. Unload them, or switch its language models off, first."
            )
        if node.allocated_cpu_cores or node.allocated_memory_in_gigabytes or node.allocated_disk_in_gigabytes:
            raise ConflictError(
                f"{node.name} still has instances on it. Delete them first, then remove the Mac. "
                "To stop new instances landing on it meanwhile, put it in maintenance. "
                "If the Mac is gone for good and shows offline, it can be removed together with its instances."
            )
        node_name = node.name
        await self.node_repository.delete_node(node)
        await self.audit_log_service.record(
            actor, AuditAction.NODE_REMOVED, node_id, node_name, {"agent_url": node.agent_url}
        )

    async def record_heartbeat(
        self, node_id: uuid.UUID, agent_token: str | None, report: HeartbeatRequest
    ) -> NodeResponse:
        node = await self._get_node_with_agent_token(node_id, agent_token)
        node.total_cpu_cores = report.total_cpu_cores
        node.total_memory_in_gigabytes = report.total_memory_in_gigabytes
        node.total_disk_in_gigabytes = report.total_disk_in_gigabytes
        node.agent_version = report.agent_version
        node.last_heartbeat_at = datetime.now(UTC)
        if node.status != NodeStatus.MAINTENANCE:
            node.status = NodeStatus.ONLINE.value
        if report.address is not None:
            await self._follow_reported_address(node, report.address)
        if report.instance_network in {network.value for network in InstanceNetwork}:
            node.instance_network = report.instance_network
        if report.inference_engine is not None:
            reported_state = report.inference_engine.state
            known_state = reported_state in {state.value for state in InferenceEngineState}
            node.inference_engine_state = reported_state if known_state else None
            node.inference_engine_version = (report.inference_engine.version or "")[:50] or None
            node.inference_engine_problem = (report.inference_engine.problem or "")[:1000] or None
            if report.inference_engine.exo_node_id:
                node.inference_engine_node_id = report.inference_engine.exo_node_id[:200]
        if "thunderbolt_address" in report.model_fields_set:
            node.thunderbolt_address = self._usable_thunderbolt_address(report.thunderbolt_address)
        return self._to_response(await self.node_repository.save_node(node))

    async def _follow_reported_address(self, node: Node, reported_address: str) -> None:
        """Keeps the agent URL and the ssh address current when the Mac's IP address changes (a new DHCP lease).

        Only addresses given as an IP address follow; a host name an admin typed in is kept as it is,
        except one that only works on the Mac itself (localhost), which the real address replaces.
        Addresses the other Macs cannot use (this Mac's loopback, for example while developing) are ignored.
        """
        try:
            address = ipaddress.IPv4Address(reported_address)
        except ValueError:
            return
        if address.is_loopback or address.is_unspecified or address.is_link_local:
            return

        values_before = {"agent_url": node.agent_url, "public_address": node.public_address}
        agent_url = urlsplit(node.agent_url)
        if self._is_ip_address(agent_url.hostname or ""):
            port = f":{agent_url.port}" if agent_url.port else ""
            node.agent_url = f"{agent_url.scheme}://{address}{port}"
        if self._is_ip_address(node.public_address) or is_only_reachable_from_the_mac_itself(node.public_address):
            node.public_address = str(address)

        values_after = {"agent_url": node.agent_url, "public_address": node.public_address}
        described_changes = self.audit_log_service.describe_changes(values_before, values_after)
        if described_changes:
            await self.audit_log_service.record(
                None, AuditAction.NODE_ADDRESS_CHANGED, node.id, node.name, described_changes
            )

    # ── Copying database backups between Macs ────────────────────────────────

    async def set_backup_copy_settings(
        self, node_id: uuid.UUID, agent_token: str | None, request: BackupCopySettingsRequest
    ) -> BackupCopyPlan:
        """setup-mac.sh on a Mac: the user it runs as, and on Mac #1 the key it copies backups with."""
        node = await self._get_node_with_agent_token(node_id, agent_token)
        values_before = {
            "backup_copy_username": node.backup_copy_username,
            "sends_backup_copies": node.backup_copy_public_key is not None,
        }
        node.backup_copy_username = request.username
        public_key_changed = request.public_key is not None and request.public_key != node.backup_copy_public_key
        if request.public_key is not None:
            node.backup_copy_public_key = request.public_key
        saved_node = await self.node_repository.save_node(node)

        values_after = {
            "backup_copy_username": saved_node.backup_copy_username,
            "sends_backup_copies": saved_node.backup_copy_public_key is not None,
        }
        described_changes = self.audit_log_service.describe_changes(values_before, values_after)
        if public_key_changed and "sends_backup_copies" not in described_changes:
            # A public key, but long and meaningless in the log: only that it changed.
            described_changes["backup_copy_public_key"] = {"from": "an older key", "to": "a new key"}
        if described_changes:
            await self.audit_log_service.record(
                None, AuditAction.NODE_BACKUP_COPY_SET, saved_node.id, saved_node.name, described_changes
            )
        return await self._backup_copy_plan_for(saved_node)

    async def get_backup_copy_plan(self, node_id: uuid.UUID, agent_token: str | None) -> BackupCopyPlan:
        """database-backup.sh on Mac #1 (where to copy to), setup-mac.sh on the others (whose key to let in)."""
        return await self._backup_copy_plan_for(await self._get_node_with_agent_token(node_id, agent_token))

    async def _backup_copy_plan_for(self, this_node: Node) -> BackupCopyPlan:
        other_nodes = [node for node in await self.node_repository.list_nodes() if node.id != this_node.id]
        return BackupCopyPlan(
            # Macs that told which user they run as; those that did not (set up before this) are left out
            # until setup-mac.sh node runs on them again.
            destinations=[
                BackupCopyDestination(
                    name=node.name,
                    address=node.public_address,
                    username=node.backup_copy_username,
                    is_online=self._has_recent_heartbeat(node) and node.status != NodeStatus.MAINTENANCE,
                )
                for node in other_nodes
                if node.backup_copy_username is not None
            ],
            senders=[
                BackupCopySender(name=node.name, public_key=node.backup_copy_public_key)
                for node in other_nodes
                if node.backup_copy_public_key is not None
            ],
        )

    async def list_own_usernames_of_macs(self) -> set[str]:
        """The macOS users the Macs run Trinity as (setup-mac.sh reports them), so people's own accounts on
        the Macs never take one of their names."""
        return {node.backup_copy_username for node in await self.node_repository.list_nodes() if node.backup_copy_username}

    async def authenticate_agent(self, node_id: uuid.UUID, agent_token: str | None) -> NodeResponse:
        """For requests a Mac makes with its agent token instead of a user login."""
        return self._to_response(await self._get_node_with_agent_token(node_id, agent_token))

    async def mark_silent_nodes_offline(self) -> list[str]:
        """Scheduled job: Macs marked online that stopped sending heartbeats become offline. Returns their names.

        Placement and the portal already treat them as offline; this keeps the stored status honest.
        """
        silent_nodes = [
            node
            for node in await self.node_repository.list_nodes_with_status_for_update(NodeStatus.ONLINE.value)
            if not self._has_recent_heartbeat(node)
        ]
        for node in silent_nodes:
            node.status = NodeStatus.OFFLINE.value
            await self.node_repository.save_node(node)
        return [node.name for node in silent_nodes]

    # ── Capacity, used by the instances module ───────────────────────────────

    async def choose_and_reserve_node(self, size: CapacityRequest) -> NodeResponse:
        """Picks the online Mac with the most free memory that fits, and reserves the space on it.

        The rows stay locked until the request's transaction ends, so two people creating
        instances at the same moment cannot both take the last free space.
        """
        candidates = [
            node
            for node in await self.node_repository.list_nodes_with_status_for_update(NodeStatus.ONLINE.value)
            if self._has_recent_heartbeat(node) and self._fits(node, size)
        ]
        if not candidates:
            raise ConflictError(
                "No Mac has enough free capacity for this size right now. Try a smaller size or ask an admin."
            )

        chosen_node = max(candidates, key=lambda node: self._free_memory_in_gigabytes(node))
        chosen_node.allocated_cpu_cores += size.cpu_cores
        chosen_node.allocated_memory_in_gigabytes += size.memory_in_gigabytes
        chosen_node.allocated_disk_in_gigabytes += size.disk_in_gigabytes
        return self._to_response(await self.node_repository.save_node(chosen_node))

    async def release_capacity(self, node_id: uuid.UUID, size: CapacityRequest) -> None:
        node = await self.node_repository.get_node_by_id_for_update(node_id)
        if node is None:
            return
        node.allocated_cpu_cores = max(0, node.allocated_cpu_cores - size.cpu_cores)
        node.allocated_memory_in_gigabytes = max(0, node.allocated_memory_in_gigabytes - size.memory_in_gigabytes)
        node.allocated_disk_in_gigabytes = max(0, node.allocated_disk_in_gigabytes - size.disk_in_gigabytes)
        await self.node_repository.save_node(node)

    # ── Language models, used by the language models and inference modules ───

    async def reserve_language_model_memory(self, memory_by_node: dict[uuid.UUID, int]) -> bool:
        """Takes memory on each Mac for a model being loaded, all or nothing. False when one of them lacks room
        (instances may have taken it: first come, first served) or is not online.

        Locks the rows like choose_and_reserve_node, in a fixed order, until the request's transaction ends.
        """
        nodes: list[Node] = []
        for node_id in sorted(memory_by_node):
            node = await self.node_repository.get_node_by_id_for_update(node_id)
            if node is None or node.status != NodeStatus.ONLINE or not self._has_recent_heartbeat(node):
                return False
            if self._free_memory_in_gigabytes(node) < memory_by_node[node_id]:
                return False
            nodes.append(node)
        for node in nodes:
            node.language_model_memory_in_gigabytes += memory_by_node[node.id]
            await self.node_repository.save_node(node)
        return True

    async def release_language_model_memory(self, memory_by_node: dict[uuid.UUID, int]) -> None:
        for node_id in sorted(memory_by_node):
            node = await self.node_repository.get_node_by_id_for_update(node_id)
            if node is None:
                continue
            node.language_model_memory_in_gigabytes = max(
                0, node.language_model_memory_in_gigabytes - memory_by_node[node_id]
            )
            await self.node_repository.save_node(node)

    async def ask_inference_engine(
        self,
        node_id: uuid.UUID,
        method: str,
        path: str,
        query: list[tuple[str, str]] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Sends a request to exo on that Mac, through its node-agent (exo's own API has no login)."""
        node = await self._get_node_or_raise(node_id)
        return await self.node_repository.ask_inference_engine(node, method, path, query or [], json)

    async def stream_from_inference_engine(
        self, node_id: uuid.UUID, path: str, json: dict[str, Any]
    ) -> InferenceEngineAnswer:
        """A request to exo on that Mac whose answer streams back (the language model gateway's chats)."""
        node = await self._get_node_or_raise(node_id)
        return await self.node_repository.stream_from_inference_engine(node, path, json)

    async def sign_for_node(self, node_id: uuid.UUID, message: str) -> str:
        """A signature only that Mac's node-agent can check (with its agent token), for example a ticket that
        lets another Mac copy a model from it. The agent token itself never leaves the backend."""
        node = await self._get_node_or_raise(node_id)
        return hmac.new(node.agent_token.encode(), message.encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def _usable_thunderbolt_address(reported_address: str | None) -> str | None:
        try:
            address = ipaddress.IPv4Address((reported_address or "").strip())
        except ValueError:
            return None
        return None if address.is_loopback or address.is_unspecified else str(address)

    # ── VMs on a node, used by the instances module ──────────────────────────

    async def create_virtual_machine(
        self, node_id: uuid.UUID, specification: VirtualMachineSpecification
    ) -> VirtualMachineDetails:
        node = await self._get_node_or_raise(node_id)
        response = await self.node_repository.create_virtual_machine(node, specification.model_dump())
        return VirtualMachineDetails.model_validate(response)

    async def start_virtual_machine(self, node_id: uuid.UUID, virtual_machine_name: str) -> VirtualMachineDetails:
        node = await self._get_node_or_raise(node_id)
        return VirtualMachineDetails.model_validate(
            await self.node_repository.start_virtual_machine(node, virtual_machine_name)
        )

    async def stop_virtual_machine(self, node_id: uuid.UUID, virtual_machine_name: str) -> VirtualMachineDetails:
        node = await self._get_node_or_raise(node_id)
        return VirtualMachineDetails.model_validate(
            await self.node_repository.stop_virtual_machine(node, virtual_machine_name)
        )

    async def delete_virtual_machine(self, node_id: uuid.UUID, virtual_machine_name: str) -> None:
        node = await self._get_node_or_raise(node_id)
        await self.node_repository.delete_virtual_machine(node, virtual_machine_name)

    async def replace_virtual_machine_ssh_keys(
        self, node_id: uuid.UUID, virtual_machine_name: str, username: str, ssh_public_keys: list[str]
    ) -> None:
        node = await self._get_node_or_raise(node_id)
        await self.node_repository.replace_ssh_keys(
            node, virtual_machine_name, {"username": username, "ssh_public_keys": ssh_public_keys}
        )

    async def replace_virtual_machine_open_ports(
        self, node_id: uuid.UUID, virtual_machine_name: str, ports: list[int]
    ) -> None:
        """The TCP ports open in a running bridged VM's firewall, besides ssh."""
        node = await self._get_node_or_raise(node_id)
        await self.node_repository.replace_open_ports(node, virtual_machine_name, ports)

    async def get_virtual_machine(self, node_id: uuid.UUID, virtual_machine_name: str) -> VirtualMachineDetails:
        node = await self._get_node_or_raise(node_id)
        response = await self.node_repository.get_virtual_machine(node, virtual_machine_name)
        if response is None:
            return VirtualMachineDetails(name=virtual_machine_name, state=VirtualMachineState.NOT_FOUND)
        return VirtualMachineDetails.model_validate(response)

    # ── Rules shared by the methods above ────────────────────────────────────

    @staticmethod
    def _has_recent_heartbeat(node: Node) -> bool:
        return node.last_heartbeat_at is not None and datetime.now(UTC) - node.last_heartbeat_at < HEARTBEAT_TIMEOUT

    @staticmethod
    def _free_cpu_cores(node: Node) -> int:
        return node.total_cpu_cores - node.reserved_cpu_cores - node.allocated_cpu_cores

    @staticmethod
    def _free_memory_in_gigabytes(node: Node) -> int:
        """What neither macOS, instances nor loaded language models hold."""
        return (
            node.total_memory_in_gigabytes
            - node.reserved_memory_in_gigabytes
            - node.allocated_memory_in_gigabytes
            - node.language_model_memory_in_gigabytes
        )

    @staticmethod
    def _free_disk_in_gigabytes(node: Node) -> int:
        return node.total_disk_in_gigabytes - node.reserved_disk_in_gigabytes - node.allocated_disk_in_gigabytes

    def _fits(self, node: Node, size: CapacityRequest) -> bool:
        return (
            self._free_cpu_cores(node) >= size.cpu_cores
            and self._free_memory_in_gigabytes(node) >= size.memory_in_gigabytes
            and self._free_disk_in_gigabytes(node) >= size.disk_in_gigabytes
        )

    @staticmethod
    def _is_ip_address(text: str) -> bool:
        try:
            ipaddress.ip_address(text)
        except ValueError:
            return False
        return True

    @staticmethod
    def _new_join_code() -> str:
        return secrets.token_hex(16)

    async def _get_or_create_join_code(self, first_join_code: str) -> NodeJoinCode:
        """The saved code. The first time, the one from the install (NODE_JOIN_CODE), or a new one."""
        join_code = await self.node_repository.get_join_code()
        if join_code is None:
            join_code = await self.node_repository.save_join_code(
                NodeJoinCode(code=first_join_code.strip() or self._new_join_code(), created_at=datetime.now(UTC))
            )
        return join_code

    async def _get_node_with_agent_token(self, node_id: uuid.UUID, agent_token: str | None) -> Node:
        node = await self.node_repository.get_node_by_id(node_id)
        # Same answer for "no such node" and "wrong token", so nothing is given away.
        if node is None or agent_token is None or not secrets.compare_digest(node.agent_token, agent_token):
            raise AuthenticationError("Unknown node or wrong agent token.")
        return node

    async def _get_node_or_raise(self, node_id: uuid.UUID) -> Node:
        node = await self.node_repository.get_node_by_id(node_id)
        if node is None:
            raise NotFoundError("Node not found.")
        return node

    def _to_response(self, node: Node) -> NodeResponse:
        status = NodeStatus(node.status)
        # The stored status says "online" until the next change; a missing heartbeat overrides it.
        if status == NodeStatus.ONLINE and not self._has_recent_heartbeat(node):
            status = NodeStatus.OFFLINE
        return NodeResponse(
            id=node.id,
            name=node.name,
            agent_url=node.agent_url,
            public_address=node.public_address,
            status=status,
            instance_network=InstanceNetwork(node.instance_network),
            total_cpu_cores=node.total_cpu_cores,
            total_memory_in_gigabytes=node.total_memory_in_gigabytes,
            total_disk_in_gigabytes=node.total_disk_in_gigabytes,
            reserved_cpu_cores=node.reserved_cpu_cores,
            reserved_memory_in_gigabytes=node.reserved_memory_in_gigabytes,
            reserved_disk_in_gigabytes=node.reserved_disk_in_gigabytes,
            allocated_cpu_cores=node.allocated_cpu_cores,
            allocated_memory_in_gigabytes=node.allocated_memory_in_gigabytes,
            allocated_disk_in_gigabytes=node.allocated_disk_in_gigabytes,
            free_cpu_cores=max(0, self._free_cpu_cores(node)),
            free_memory_in_gigabytes=max(0, self._free_memory_in_gigabytes(node)),
            free_disk_in_gigabytes=max(0, self._free_disk_in_gigabytes(node)),
            agent_version=node.agent_version,
            last_heartbeat_at=node.last_heartbeat_at,
            created_at=node.created_at,
            runs_language_models=node.runs_language_models,
            inference_engine=InferenceEngineStatus(
                state=InferenceEngineState(node.inference_engine_state) if node.inference_engine_state else None,
                version=node.inference_engine_version,
                problem=node.inference_engine_problem,
                exo_node_id=node.inference_engine_node_id,
            ),
            language_model_memory_in_gigabytes=node.language_model_memory_in_gigabytes,
            thunderbolt_address=node.thunderbolt_address,
        )
