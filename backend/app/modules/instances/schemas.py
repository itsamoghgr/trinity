"""Request and response shapes for instances and base images."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.modules.nodes.schemas import InstanceNetwork, VirtualMachineCreationStep
from app.modules.users.schemas import EmailAddress


def trim_and_lowercase(value: object) -> object:
    """Runs before the pattern check, so "Web-Server" is accepted and stored as "web-server"."""
    return value.strip().lower() if isinstance(value, str) else value


# Lowercase letters, digits and hyphens, starting with a letter: safe as a hostname.
InstanceName = Annotated[str, BeforeValidator(trim_and_lowercase), StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,39}$")]


class InstanceStatus(StrEnum):
    PENDING = "pending"  # saved, waiting for the background job
    CREATING = "creating"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    DELETING = "deleting"
    DELETED = "deleted"
    FAILED = "failed"


class InstanceImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    default_username: str
    minimum_disk_in_gigabytes: int


class InstanceCreateRequest(BaseModel):
    name: InstanceName
    image_id: uuid.UUID
    cpu_cores: Annotated[int, Field(ge=1, le=64)] = 2
    memory_in_gigabytes: Annotated[int, Field(ge=1, le=512)] = 4
    disk_in_gigabytes: Annotated[int, Field(ge=10, le=4000)] = 50
    # Which of my SSH keys may log in. Left out: all of them.
    ssh_key_ids: list[uuid.UUID] | None = None


class InstanceSshKeysRequest(BaseModel):
    """Which of the owner's SSH keys may log in to the instance, at least one."""

    ssh_key_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=20)]


class InstanceSshKeyResponse(BaseModel):
    """One of the owner's keys that may log in. The public key itself is not repeated here."""

    id: uuid.UUID
    name: str
    fingerprint: str


class InstanceShareRequest(BaseModel):
    """The co-worker's email, as in their Trinity account."""

    email: EmailAddress


class InstanceShareResponse(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    created_at: datetime


class InstanceOpenPortRequest(BaseModel):
    """A TCP port to open in a bridged instance's firewall. ssh (22) is always open."""

    port: Annotated[int, Field(ge=1, le=65535)]
    # What runs there, for example "web app".
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None


class InstanceOpenPortResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    port: int
    name: str | None
    created_at: datetime


class InstanceResponse(BaseModel):
    id: uuid.UUID
    name: str
    owner_user_id: uuid.UUID
    owner_full_name: str
    # True when the owner shared it with the person asking: they may log in, but not change it.
    is_shared_with_me: bool
    # How many people the owner shared it with.
    shared_with_count: int
    # The owner's SSH keys that may log in (people it is shared with use all of their own keys).
    ssh_keys: list[InstanceSshKeyResponse] = []
    node_name: str | None
    # How its Mac connects instances: bridged (own address on the network), or private. Empty once the Mac is removed.
    instance_network: InstanceNetwork | None = None
    # TCP ports opened in its firewall (bridged only), besides ssh (22), which is always open.
    open_ports: list[InstanceOpenPortResponse] = []
    image_name: str
    cpu_cores: int
    memory_in_gigabytes: int
    disk_in_gigabytes: int
    status: InstanceStatus
    ip_address: str | None
    # Ready to copy, only while the instance is running.
    ssh_command: str | None
    # The parts of ssh_command, for the portal's ~/.ssh/config entry and scp examples. Only while running.
    ssh_username: str | None = None
    ssh_jump_host: str | None = None  # for example trinity-jump@172.26.194.40; empty when reached directly
    failure_message: str | None
    # While creating: the current step and the download percentage (empty when unknown).
    creation_step: VirtualMachineCreationStep | None
    download_percent: int | None
    status_changed_at: datetime
    expires_at: datetime | None
    last_started_at: datetime | None
    last_stopped_at: datetime | None
    created_at: datetime
    updated_at: datetime
