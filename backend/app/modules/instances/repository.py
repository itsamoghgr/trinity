"""Data access for instances: the instances, instance_images, instance_shares, instance_ssh_keys and
instance_open_ports tables, and queuing background jobs.

Only InstanceService uses this repository.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.modules.instances.models import Instance, InstanceImage, InstanceOpenPort, InstanceShare, InstanceSshKey

JOBS_WAITING_FOR_COMMIT = "instance_jobs_waiting_for_commit"


@dataclass
class ResourceUsage:
    number_of_instances: int
    cpu_cores: int
    memory_in_gigabytes: int
    disk_in_gigabytes: int


class InstanceRepository:
    def __init__(self, database_session: AsyncSession) -> None:
        self.database_session = database_session

    # ── Base images ──────────────────────────────────────────────────────────

    async def list_images(self, only_enabled: bool) -> list[InstanceImage]:
        query = select(InstanceImage).order_by(InstanceImage.name)
        if only_enabled:
            query = query.where(InstanceImage.is_enabled.is_(True))
        return list(await self.database_session.scalars(query))

    async def get_image_by_id(self, image_id: uuid.UUID) -> InstanceImage | None:
        return await self.database_session.get(InstanceImage, image_id)

    # ── Instances ────────────────────────────────────────────────────────────

    async def list_instances(self, owner_user_id: uuid.UUID | None) -> list[Instance]:
        """Instances that are not deleted; all of them when owner_user_id is None."""
        query = select(Instance).where(Instance.deleted_at.is_(None)).order_by(Instance.created_at)
        if owner_user_id is not None:
            query = query.where(Instance.owner_user_id == owner_user_id)
        return list(await self.database_session.scalars(query))

    async def list_instances_on_node(self, node_id: uuid.UUID, status: str) -> list[Instance]:
        query = (
            select(Instance)
            .where(Instance.node_id == node_id, Instance.status == status, Instance.deleted_at.is_(None))
            .order_by(Instance.created_at)
        )
        return list(await self.database_session.scalars(query))

    async def list_instances_on_node_for_update(self, node_id: uuid.UUID) -> list[Instance]:
        """Every instance on the Mac that is not deleted, in any status, locked until the transaction ends."""
        query = (
            select(Instance)
            .where(Instance.node_id == node_id, Instance.deleted_at.is_(None))
            .order_by(Instance.created_at)
            .with_for_update()
        )
        return list(await self.database_session.scalars(query))

    async def get_instance_by_id(self, instance_id: uuid.UUID) -> Instance | None:
        return await self.database_session.get(Instance, instance_id)

    async def get_instance_by_id_for_update(self, instance_id: uuid.UUID) -> Instance | None:
        """Locks the row until the transaction ends, so two actions on one instance do not overlap."""
        return await self.database_session.scalar(
            select(Instance).where(Instance.id == instance_id).with_for_update()
        )

    async def list_instances_shared_with(self, user_id: uuid.UUID) -> list[Instance]:
        query = (
            select(Instance)
            .join(InstanceShare, InstanceShare.instance_id == Instance.id)
            .where(InstanceShare.user_id == user_id, Instance.deleted_at.is_(None))
            .order_by(Instance.created_at)
        )
        return list(await self.database_session.scalars(query))

    # ── Sharing ──────────────────────────────────────────────────────────────

    async def list_shares(self, instance_ids: list[uuid.UUID]) -> list[InstanceShare]:
        if not instance_ids:
            return []
        query = (
            select(InstanceShare)
            .where(InstanceShare.instance_id.in_(instance_ids))
            .order_by(InstanceShare.created_at)
        )
        return list(await self.database_session.scalars(query))

    async def get_share(self, instance_id: uuid.UUID, user_id: uuid.UUID) -> InstanceShare | None:
        return await self.database_session.get(InstanceShare, (instance_id, user_id))

    async def add_share(self, share: InstanceShare) -> InstanceShare:
        self.database_session.add(share)
        await self._save_changes(conflict_message="This instance is already shared with that person.")
        return share

    async def delete_share(self, share: InstanceShare) -> None:
        await self.database_session.delete(share)
        await self.database_session.flush()

    # ── The owner's SSH keys chosen for each instance ────────────────────────

    async def list_instance_ssh_keys(self, instance_ids: list[uuid.UUID]) -> list[InstanceSshKey]:
        if not instance_ids:
            return []
        query = select(InstanceSshKey).where(InstanceSshKey.instance_id.in_(instance_ids))
        return list(await self.database_session.scalars(query))

    async def replace_instance_ssh_keys(self, instance_id: uuid.UUID, ssh_key_ids: list[uuid.UUID]) -> None:
        await self.database_session.execute(delete(InstanceSshKey).where(InstanceSshKey.instance_id == instance_id))
        self.database_session.add_all(
            InstanceSshKey(instance_id=instance_id, ssh_key_id=ssh_key_id) for ssh_key_id in ssh_key_ids
        )
        await self.database_session.flush()

    async def remove_ssh_key_from_instances(self, owner_user_id: uuid.UUID, ssh_key_id: uuid.UUID) -> list[uuid.UUID]:
        """Takes the key off every instance of this owner that had it. Returns those instances' ids."""
        owned_instance_ids = select(Instance.id).where(Instance.owner_user_id == owner_user_id)
        result = await self.database_session.execute(
            delete(InstanceSshKey)
            .where(InstanceSshKey.ssh_key_id == ssh_key_id, InstanceSshKey.instance_id.in_(owned_instance_ids))
            .returning(InstanceSshKey.instance_id)
        )
        return list(result.scalars())

    # ── Ports opened in the firewall of bridged instances ────────────────────

    async def list_open_ports(self, instance_ids: list[uuid.UUID]) -> list[InstanceOpenPort]:
        if not instance_ids:
            return []
        query = (
            select(InstanceOpenPort)
            .where(InstanceOpenPort.instance_id.in_(instance_ids))
            .order_by(InstanceOpenPort.port)
        )
        return list(await self.database_session.scalars(query))

    async def get_open_port(self, instance_id: uuid.UUID, port: int) -> InstanceOpenPort | None:
        return await self.database_session.get(InstanceOpenPort, (instance_id, port))

    async def add_open_port(self, open_port: InstanceOpenPort) -> InstanceOpenPort:
        self.database_session.add(open_port)
        await self._save_changes(conflict_message=f"Port {open_port.port} is already open.")
        return open_port

    async def delete_open_port(self, open_port: InstanceOpenPort) -> None:
        await self.database_session.delete(open_port)
        await self.database_session.flush()

    async def get_usage_of_owner(self, owner_user_id: uuid.UUID) -> ResourceUsage:
        row = (
            await self.database_session.execute(
                select(
                    func.count(),
                    func.coalesce(func.sum(Instance.cpu_cores), 0),
                    func.coalesce(func.sum(Instance.memory_in_gigabytes), 0),
                    func.coalesce(func.sum(Instance.disk_in_gigabytes), 0),
                ).where(Instance.owner_user_id == owner_user_id, Instance.deleted_at.is_(None))
            )
        ).one()
        return ResourceUsage(*row)

    async def add_instance(self, instance: Instance) -> Instance:
        self.database_session.add(instance)
        await self._save_changes(conflict_message=f"You already have an instance named '{instance.name}'.")
        return instance

    async def save_instance(self, instance: Instance) -> Instance:
        await self._save_changes(conflict_message="Could not save the instance.")
        return instance

    async def save_progress(self) -> None:
        """Background jobs only: commit now, so the portal sees each step (creating, running) as it happens."""
        await self.database_session.commit()

    # ── Background jobs ──────────────────────────────────────────────────────

    def queue_job_after_commit(self, job_name: str, instance_id: uuid.UUID) -> None:
        """Sends the job to Celery only once the instance is really saved.

        If it were sent straight away, the worker could start before the request's transaction
        is committed and not find the instance. If the transaction is rolled back, nothing is sent.
        """
        session = self.database_session.sync_session
        waiting_jobs = session.info.setdefault(JOBS_WAITING_FOR_COMMIT, [])
        if not event.contains(session, "after_commit", _send_waiting_jobs):
            event.listen(session, "after_commit", _send_waiting_jobs)
            event.listen(session, "after_rollback", _forget_waiting_jobs)
        waiting_jobs.append((job_name, str(instance_id)))

    async def _save_changes(self, conflict_message: str) -> None:
        try:
            await self.database_session.flush()
        except IntegrityError as error:
            raise ConflictError(conflict_message) from error


def _send_waiting_jobs(session: Session) -> None:
    # Imported here, not at the top: app.worker imports this module, so a top-level import would loop.
    from app.worker import celery_app

    for job_name, instance_id in session.info.pop(JOBS_WAITING_FOR_COMMIT, []):
        celery_app.send_task(job_name, args=[instance_id])


def _forget_waiting_jobs(session: Session) -> None:
    session.info.pop(JOBS_WAITING_FOR_COMMIT, None)
