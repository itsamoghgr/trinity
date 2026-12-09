"""Shapes of the messages the backend sends about VMs. They match backend/app/modules/nodes/schemas.py."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

# Only VMs created by Trinity are ever touched, never other VMs someone made on this Mac by hand.
VirtualMachineName = Annotated[str, StringConstraints(pattern=r"^trinity-[a-z0-9-]{1,60}$")]
# A Linux user name; checked strictly because it is used inside a command in the VM.
LinuxUsername = Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_-]{0,31}$")]


class VirtualMachineState(StrEnum):
    CREATING = "creating"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"
    NOT_FOUND = "not_found"


class CreationStep(StrEnum):
    """The steps of creating a VM, in order. They match backend/app/modules/nodes/schemas.py."""

    GETTING_IMAGE = "getting_image"  # downloading the base image the first time, copying it after that
    STARTING = "starting"
    WAITING_FOR_NETWORK = "waiting_for_network"
    ADDING_SSH_KEYS = "adding_ssh_keys"


class VirtualMachineSpecification(BaseModel):
    name: VirtualMachineName
    image: Annotated[str, StringConstraints(min_length=1, max_length=255)]
    username: LinuxUsername
    cpu_cores: Annotated[int, Field(ge=1, le=64)]
    memory_in_gigabytes: Annotated[int, Field(ge=1, le=512)]
    disk_in_gigabytes: Annotated[int, Field(ge=10, le=4000)]
    ssh_public_keys: Annotated[list[str], Field(min_length=1)]


class SshKeysReplacement(BaseModel):
    """The full list of keys that may log in to a running VM: the ones the owner chose and those of people
    it is shared with. It may be empty (the owner deleted the only key it had): then nobody can log in."""

    username: LinuxUsername
    ssh_public_keys: list[str]


class OpenPortsReplacement(BaseModel):
    """The TCP ports the owner opened in a bridged VM's firewall, besides ssh (22), which is always open.

    Checked strictly: each number is used inside a command in the VM.
    """

    ports: Annotated[list[Annotated[int, Field(ge=1, le=65535)]], Field(max_length=20)]


class VirtualMachineDetails(BaseModel):
    name: str
    state: VirtualMachineState
    ip_address: str | None = None
    error_message: str | None = None
    # Only while creating: the current step, and how much of the base image is downloaded (when Tart says).
    creation_step: CreationStep | None = None
    download_percent: int | None = None
