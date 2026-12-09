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


class VirtualMachineSpecification(BaseModel):
    name: VirtualMachineName
    image: Annotated[str, StringConstraints(min_length=1, max_length=255)]
    username: LinuxUsername
    cpu_cores: Annotated[int, Field(ge=1, le=64)]
    memory_in_gigabytes: Annotated[int, Field(ge=1, le=512)]
    disk_in_gigabytes: Annotated[int, Field(ge=10, le=4000)]
    ssh_public_keys: Annotated[list[str], Field(min_length=1)]


class VirtualMachineDetails(BaseModel):
    name: str
    state: VirtualMachineState
    ip_address: str | None = None
    error_message: str | None = None
