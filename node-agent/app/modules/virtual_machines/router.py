"""HTTP endpoints the backend calls to manage VMs on this Mac. Endpoints only call VirtualMachineService."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.authentication import require_agent_token
from app.modules.virtual_machines.dependencies import get_virtual_machine_service
from app.modules.virtual_machines.schemas import (
    OpenPortsReplacement,
    SshKeysReplacement,
    VirtualMachineDetails,
    VirtualMachineName,
    VirtualMachineSpecification,
)
from app.modules.virtual_machines.service import VirtualMachineService

router = APIRouter(prefix="/vms", tags=["virtual_machines"], dependencies=[Depends(require_agent_token)])

VirtualMachineServiceDependency = Annotated[VirtualMachineService, Depends(get_virtual_machine_service)]


@router.post("", response_model=VirtualMachineDetails, status_code=status.HTTP_202_ACCEPTED)
async def create_virtual_machine(
    specification: VirtualMachineSpecification, virtual_machine_service: VirtualMachineServiceDependency
):
    return await virtual_machine_service.create(specification)


@router.get("/{name}", response_model=VirtualMachineDetails)
async def get_virtual_machine(name: VirtualMachineName, virtual_machine_service: VirtualMachineServiceDependency):
    return await virtual_machine_service.get(name)


@router.post("/{name}/start", response_model=VirtualMachineDetails)
async def start_virtual_machine(name: VirtualMachineName, virtual_machine_service: VirtualMachineServiceDependency):
    return await virtual_machine_service.start(name)


@router.post("/{name}/stop", response_model=VirtualMachineDetails)
async def stop_virtual_machine(name: VirtualMachineName, virtual_machine_service: VirtualMachineServiceDependency):
    return await virtual_machine_service.stop(name)


@router.put("/{name}/ssh-keys", status_code=status.HTTP_204_NO_CONTENT)
async def replace_ssh_keys(
    name: VirtualMachineName, replacement: SshKeysReplacement, virtual_machine_service: VirtualMachineServiceDependency
) -> None:
    """Replaces who may log in to a running VM (the owner and the people it is shared with)."""
    await virtual_machine_service.replace_ssh_keys(name, replacement)


@router.put("/{name}/open-ports", status_code=status.HTTP_204_NO_CONTENT)
async def replace_open_ports(
    name: VirtualMachineName, replacement: OpenPortsReplacement, virtual_machine_service: VirtualMachineServiceDependency
) -> None:
    """Replaces the ports the portal opened in a running bridged VM's firewall (ssh stays open)."""
    await virtual_machine_service.replace_open_ports(name, replacement)


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_virtual_machine(
    name: VirtualMachineName, virtual_machine_service: VirtualMachineServiceDependency
) -> None:
    await virtual_machine_service.delete(name)
