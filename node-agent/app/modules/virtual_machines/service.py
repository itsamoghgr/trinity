"""The steps to create, start, stop and delete a VM on this Mac, and what to report about it.

Creating takes minutes, so create() returns straight away with "creating" and the steps run in
the background; the backend keeps asking get() until the VM is running or failed.
"""

import asyncio

from app.core.errors import ConflictError, NotFoundError, TartCommandError
from app.core.logging import get_logger
from app.modules.virtual_machines.repository import VirtualMachineRepository
from app.modules.virtual_machines.schemas import (
    CreationStep,
    OpenPortsReplacement,
    SshKeysReplacement,
    VirtualMachineDetails,
    VirtualMachineSpecification,
    VirtualMachineState,
)

logger = get_logger(__name__)

WAIT_FOR_IP_ADDRESS_IN_SECONDS = 300
# Right after boot the guest agent inside the VM may not be ready yet, so the setup is retried.
SETUP_ATTEMPTS = 20
SECONDS_BETWEEN_SETUP_ATTEMPTS = 6
QUICK_IP_ADDRESS_LOOKUP_IN_SECONDS = 2

# Runs inside the new VM as root. The SSH keys arrive on standard input; $1 is the user name.
# 1. Puts the keys in the user's authorized_keys.
# 2. Keeps sudo working without a password, then locks the image's built-in password
#    so only the owner's SSH key can log in.
# 3. Turns off password logins for SSH. Ubuntu 24.04 starts sshd only when someone connects
#    (socket activation), so a plain reload fails while nobody is connected; try-reload-or-restart
#    reloads a running sshd and does nothing otherwise, and the next connection reads the new settings.
# 4. $2 is "bridged" when the VM has its own address on the office network: then its firewall is
#    turned on with only ssh open, so nothing else in it is reachable until the owner opens a port
#    (sudo ufw allow 8080). A private VM is only reachable through the trinity-jump account anyway.
SETUP_INSIDE_VIRTUAL_MACHINE = r"""
set -eu
user_name="$1"
network="$2"
home_folder="$(getent passwd "$user_name" | cut -d: -f6)"
install -d -m 700 -o "$user_name" -g "$user_name" "$home_folder/.ssh"
cat > "$home_folder/.ssh/authorized_keys"
chown "$user_name:$user_name" "$home_folder/.ssh/authorized_keys"
chmod 600 "$home_folder/.ssh/authorized_keys"
printf '%s ALL=(ALL) NOPASSWD:ALL\n' "$user_name" > /etc/sudoers.d/90-trinity
chmod 440 /etc/sudoers.d/90-trinity
passwd -l "$user_name"
mkdir -p /etc/ssh/sshd_config.d
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/00-trinity.conf
systemctl try-reload-or-restart ssh.service 2>/dev/null || systemctl try-reload-or-restart sshd.service 2>/dev/null || true
if [ "$network" = "bridged" ]; then
    command -v ufw >/dev/null 2>&1 || { apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ufw >/dev/null; }
    ufw default deny incoming >/dev/null
    ufw default allow outgoing >/dev/null
    ufw allow 22/tcp >/dev/null
    ufw --force enable >/dev/null
fi
"""


# Runs inside a running VM as root: replaces the user's authorized_keys with the keys on standard input.
REPLACE_SSH_KEYS_INSIDE_VIRTUAL_MACHINE = r"""
set -eu
user_name="$1"
home_folder="$(getent passwd "$user_name" | cut -d: -f6)"
install -d -m 700 -o "$user_name" -g "$user_name" "$home_folder/.ssh"
cat > "$home_folder/.ssh/authorized_keys.new"
chown "$user_name:$user_name" "$home_folder/.ssh/authorized_keys.new"
chmod 600 "$home_folder/.ssh/authorized_keys.new"
mv "$home_folder/.ssh/authorized_keys.new" "$home_folder/.ssh/authorized_keys"
"""


# Runs inside a running bridged VM as root: the arguments are the TCP ports the portal wants open.
# Rules the portal added carry the comment "trinity-portal"; they are removed first (highest number first,
# so the numbers of the others stay right), then the wanted ones are added. Rules someone added by hand,
# and ssh (22), are left alone. A VM without ufw (created while its Mac was private) has no firewall to change.
OPEN_PORTS_INSIDE_VIRTUAL_MACHINE = r"""
set -eu
command -v ufw >/dev/null 2>&1 || exit 0
ufw status numbered \
    | sed -n 's/^\[ *\([0-9][0-9]*\)\].*# trinity-portal$/\1/p' \
    | sort -rn \
    | while read -r rule_number; do ufw --force delete "$rule_number" >/dev/null; done
for port in "$@"; do
    ufw allow "$port/tcp" comment trinity-portal >/dev/null
done
"""


class VirtualMachineService:
    """One instance for the whole node-agent, so it remembers VMs that are still being created."""

    def __init__(self, virtual_machine_repository: VirtualMachineRepository) -> None:
        self.virtual_machine_repository = virtual_machine_repository
        self.names_being_created: set[str] = set()
        # name → (current step, download percentage or None), only while being created.
        self.creation_progress: dict[str, tuple[CreationStep, int | None]] = {}
        self.failure_messages: dict[str, str] = {}
        self.background_tasks: set[asyncio.Task] = set()

    async def create(self, specification: VirtualMachineSpecification) -> VirtualMachineDetails:
        existing_names = await self.virtual_machine_repository.list_virtual_machines()
        if specification.name in existing_names or specification.name in self.names_being_created:
            raise ConflictError(f"A VM named {specification.name} already exists on this Mac.")

        self.names_being_created.add(specification.name)
        self.failure_messages.pop(specification.name, None)
        task = asyncio.create_task(self._create_in_background(specification))
        # Keep a reference so the task is not garbage-collected while it runs.
        self.background_tasks.add(task)
        task.add_done_callback(self.background_tasks.discard)
        return VirtualMachineDetails(
            name=specification.name, state=VirtualMachineState.CREATING, creation_step=CreationStep.GETTING_IMAGE
        )

    async def get(self, name: str) -> VirtualMachineDetails:
        if name in self.names_being_created:
            creation_step, download_percent = self.creation_progress.get(name, (CreationStep.GETTING_IMAGE, None))
            return VirtualMachineDetails(
                name=name,
                state=VirtualMachineState.CREATING,
                creation_step=creation_step,
                download_percent=download_percent,
            )
        if name in self.failure_messages:
            return VirtualMachineDetails(
                name=name, state=VirtualMachineState.FAILED, error_message=self.failure_messages[name]
            )

        state = (await self.virtual_machine_repository.list_virtual_machines()).get(name)
        if state is None:
            raise NotFoundError(f"There is no VM named {name} on this Mac.")
        if state == "running":
            ip_address = await self.virtual_machine_repository.get_ip_address(
                name, QUICK_IP_ADDRESS_LOOKUP_IN_SECONDS
            )
            return VirtualMachineDetails(name=name, state=VirtualMachineState.RUNNING, ip_address=ip_address)
        return VirtualMachineDetails(name=name, state=VirtualMachineState.STOPPED)

    async def start(self, name: str) -> VirtualMachineDetails:
        details = await self.get(name)
        if details.state == VirtualMachineState.STOPPED:
            self.virtual_machine_repository.start_in_background(name)
        elif details.state != VirtualMachineState.RUNNING:
            raise ConflictError(f"Cannot start a VM that is {details.state.value}.")
        return details

    async def stop(self, name: str) -> VirtualMachineDetails:
        details = await self.get(name)
        if details.state == VirtualMachineState.RUNNING:
            await self.virtual_machine_repository.stop(name)
        elif details.state != VirtualMachineState.STOPPED:
            raise ConflictError(f"Cannot stop a VM that is {details.state.value}.")
        return await self.get(name)

    async def delete(self, name: str) -> None:
        if name in self.names_being_created:
            raise ConflictError(f"{name} is still being created; delete it once that finishes.")
        self.failure_messages.pop(name, None)

        state = (await self.virtual_machine_repository.list_virtual_machines()).get(name)
        if state is None:
            raise NotFoundError(f"There is no VM named {name} on this Mac.")
        if state == "running":
            await self.virtual_machine_repository.stop(name)
        await self.virtual_machine_repository.delete(name)

    async def replace_ssh_keys(self, name: str, replacement: SshKeysReplacement) -> None:
        """Who may log in changed (sharing, or the owner's chosen keys) while the VM keeps running."""
        existing_names = await self.virtual_machine_repository.list_virtual_machines()
        if name not in existing_names:
            raise NotFoundError(f"No VM named {name} on this Mac.")
        authorized_keys = "\n".join(replacement.ssh_public_keys) + "\n"
        command = ["sudo", "sh", "-c", REPLACE_SSH_KEYS_INSIDE_VIRTUAL_MACHINE, "trinity-keys", replacement.username]
        await self.virtual_machine_repository.run_inside(name, command, authorized_keys)

    async def replace_open_ports(self, name: str, replacement: OpenPortsReplacement) -> None:
        """The owner opened or closed a port: the VM's firewall gets the new list while it keeps running."""
        existing_names = await self.virtual_machine_repository.list_virtual_machines()
        if name not in existing_names:
            raise NotFoundError(f"No VM named {name} on this Mac.")
        ports = [str(port) for port in sorted(set(replacement.ports)) if port != 22]
        command = ["sudo", "sh", "-c", OPEN_PORTS_INSIDE_VIRTUAL_MACHINE, "trinity-ports", *ports]
        await self.virtual_machine_repository.run_inside(name, command, "")

    async def _create_in_background(self, specification: VirtualMachineSpecification) -> None:
        name = specification.name

        def move_to(step: CreationStep, download_percent: int | None = None) -> None:
            self.creation_progress[name] = (step, download_percent)

        log = logger.bind(virtual_machine=name)
        try:
            log.info("virtual_machine.getting_image", image=specification.image)
            move_to(CreationStep.GETTING_IMAGE)
            await self.virtual_machine_repository.clone(
                specification.image,
                name,
                report_download_percent=lambda percent: move_to(CreationStep.GETTING_IMAGE, percent),
            )
            await self.virtual_machine_repository.set_size(
                name, specification.cpu_cores, specification.memory_in_gigabytes, specification.disk_in_gigabytes
            )

            log.info("virtual_machine.starting")
            move_to(CreationStep.STARTING)
            self.virtual_machine_repository.start_in_background(name)
            move_to(CreationStep.WAITING_FOR_NETWORK)
            ip_address = await self.virtual_machine_repository.get_ip_address(name, WAIT_FOR_IP_ADDRESS_IN_SECONDS)
            if ip_address is None:
                raise TartCommandError(
                    "The VM started but got no network address. Console output: "
                    + self.virtual_machine_repository.read_log_tail(name)
                )

            log.info("virtual_machine.adding_ssh_keys", ip_address=ip_address)
            move_to(CreationStep.ADDING_SSH_KEYS)
            await self._set_up_inside(name, specification)
            log.info("virtual_machine.ready")
        except Exception as error:
            log.exception("virtual_machine.create_failed")
            self.failure_messages[name] = str(error)
        finally:
            self.names_being_created.discard(name)
            self.creation_progress.pop(name, None)

    async def _set_up_inside(self, name: str, specification: VirtualMachineSpecification) -> None:
        authorized_keys = "\n".join(specification.ssh_public_keys) + "\n"
        network = "bridged" if self.virtual_machine_repository.uses_bridged_network() else "private"
        command = ["sudo", "sh", "-c", SETUP_INSIDE_VIRTUAL_MACHINE, "trinity-setup", specification.username, network]
        last_error: Exception | None = None
        for _ in range(SETUP_ATTEMPTS):
            try:
                await self.virtual_machine_repository.run_inside(name, command, authorized_keys)
                return
            except TartCommandError as error:
                last_error = error
                await asyncio.sleep(SECONDS_BETWEEN_SETUP_ATTEMPTS)
        raise TartCommandError(f"Could not add the SSH keys inside the VM: {last_error}")
