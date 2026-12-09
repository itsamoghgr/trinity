"""Builds the VM repository and service. There is one service for the whole node-agent
(lru_cache), because it remembers which VMs are still being created."""

from functools import lru_cache

from app.core.configuration import get_settings
from app.modules.virtual_machines.repository import VirtualMachineRepository
from app.modules.virtual_machines.service import VirtualMachineService


@lru_cache
def get_virtual_machine_repository() -> VirtualMachineRepository:
    return VirtualMachineRepository(get_settings())


@lru_cache
def get_virtual_machine_service() -> VirtualMachineService:
    return VirtualMachineService(get_virtual_machine_repository())
