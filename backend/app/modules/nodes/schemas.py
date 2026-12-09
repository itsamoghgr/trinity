"""Request and response shapes for nodes, and the messages exchanged with a node-agent.

Other modules may use these shapes; they never use this module's models or repository.
"""

import ipaddress
import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, AnyHttpUrl, BaseModel, BeforeValidator, Field, StringConstraints


def trim_and_lowercase(value: object) -> object:
    """Runs before the pattern check, so "Mac-Studio-1" is accepted and stored as "mac-studio-1"."""
    return value.strip().lower() if isinstance(value, str) else value


NodeName = Annotated[str, BeforeValidator(trim_and_lowercase), StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,49}$")]
NotNegativeNumber = Annotated[int, Field(ge=0)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


def is_only_reachable_from_the_mac_itself(address: str) -> bool:
    """localhost, 127.0.0.1 and the like: on anyone else's computer they mean that computer, not the Mac."""
    host = address.strip().lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        parsed_address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return parsed_address.is_loopback or parsed_address.is_unspecified


def refuse_address_of_the_mac_itself(address: str) -> str:
    if is_only_reachable_from_the_mac_itself(address):
        raise ValueError(
            "this address only works on the Mac itself. Use its address on the office network, "
            "for example 172.26.194.40, so others can reach its instances."
        )
    return address


# The address people's computers use to reach the Mac (for ssh through its trinity-jump account).
PublicAddress = Annotated[Address, AfterValidator(refuse_address_of_the_mac_itself)]


class NodeStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"  # no heartbeat recently
    MAINTENANCE = "maintenance"  # set by an admin: no new instances are placed here


class InstanceNetwork(StrEnum):
    """How instances on a Mac are reached."""

    PRIVATE = "private"  # on Tart's network inside the Mac, through the trinity-jump account (ssh -J)
    BRIDGED = "bridged"  # each instance has its own address on the office network, reached directly


class VirtualMachineState(StrEnum):
    """What a node-agent reports about one VM."""

    CREATING = "creating"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"
    NOT_FOUND = "not_found"


class VirtualMachineCreationStep(StrEnum):
    """The steps a node-agent goes through to create a VM, in order. They match the node-agent's CreationStep."""

    GETTING_IMAGE = "getting_image"  # downloading the base image the first time, copying it after that
    STARTING = "starting"
    WAITING_FOR_NETWORK = "waiting_for_network"
    ADDING_SSH_KEYS = "adding_ssh_keys"


# ── Admin requests and responses ─────────────────────────────────────────────


class NodeRegistrationRequest(BaseModel):
    name: NodeName
    agent_url: AnyHttpUrl
    public_address: PublicAddress
    reserved_cpu_cores: NotNegativeNumber = 2
    reserved_memory_in_gigabytes: NotNegativeNumber = 8
    reserved_disk_in_gigabytes: NotNegativeNumber = 50


class NodeUpdateRequest(BaseModel):
    """Only the fields that are sent are changed."""

    name: NodeName | None = None
    agent_url: AnyHttpUrl | None = None
    public_address: PublicAddress | None = None
    reserved_cpu_cores: NotNegativeNumber | None = None
    reserved_memory_in_gigabytes: NotNegativeNumber | None = None
    reserved_disk_in_gigabytes: NotNegativeNumber | None = None
    # Only "maintenance" or "online" (to end maintenance) can be set by hand.
    status: NodeStatus | None = None


class NodeResponse(BaseModel):
    id: uuid.UUID
    name: str
    agent_url: str
    public_address: str
    status: NodeStatus
    instance_network: InstanceNetwork
    total_cpu_cores: int
    total_memory_in_gigabytes: int
    total_disk_in_gigabytes: int
    reserved_cpu_cores: int
    reserved_memory_in_gigabytes: int
    reserved_disk_in_gigabytes: int
    allocated_cpu_cores: int
    allocated_memory_in_gigabytes: int
    allocated_disk_in_gigabytes: int
    free_cpu_cores: int
    free_memory_in_gigabytes: int
    free_disk_in_gigabytes: int
    agent_version: str | None
    last_heartbeat_at: datetime | None
    created_at: datetime


class NodeRegistrationResponse(BaseModel):
    """agent_token is shown only once: put it in the node-agent's settings on that Mac."""

    node: NodeResponse
    agent_token: str


class NodeJoinCodeResponse(BaseModel):
    """The code setup-mac.sh node asks for. Anyone who has it can add a Mac, so it is shown to admins only."""

    code: str
    created_at: datetime


# ── Messages from setup-mac.sh ───────────────────────────────────────────────


class NodeJoinRequest(NodeRegistrationRequest):
    """Sent by setup-mac.sh node: the Mac adds itself with the join code instead of an admin's login."""

    join_code: str


# ── Messages between the backend and a node-agent ────────────────────────────


class HeartbeatRequest(BaseModel):
    """Sent by the node-agent every 30 seconds."""

    total_cpu_cores: NotNegativeNumber
    total_memory_in_gigabytes: NotNegativeNumber
    total_disk_in_gigabytes: NotNegativeNumber
    agent_version: str
    # The Mac's own IP address on the network it reaches the backend through. Older agents leave it out.
    # Kept as plain text: an address the backend cannot use is ignored, never a reason to refuse the heartbeat.
    address: str | None = None
    # How instances on this Mac are reached; older agents leave it out, and theirs are private.
    # Plain text like address: a value the backend does not know is ignored, not refused.
    instance_network: str = InstanceNetwork.PRIVATE.value


class VirtualMachineSpecification(BaseModel):
    """What the backend asks a node-agent to create."""

    name: str
    image: str
    username: str
    cpu_cores: int
    memory_in_gigabytes: int
    disk_in_gigabytes: int
    ssh_public_keys: list[str]


class VirtualMachineDetails(BaseModel):
    name: str
    state: VirtualMachineState
    ip_address: str | None = None
    error_message: str | None = None
    # Only while creating: the current step, and how much of the base image is downloaded (when known).
    creation_step: VirtualMachineCreationStep | None = None
    download_percent: int | None = None


class CapacityRequest(BaseModel):
    """The size of an instance, used to reserve or release space on a node."""

    cpu_cores: int
    memory_in_gigabytes: int
    disk_in_gigabytes: int
