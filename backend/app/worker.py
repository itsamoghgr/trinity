"""Celery application: the entry point for background jobs, as app/main.py is for HTTP requests.

Each job only builds the service it needs and calls one of its methods; the logic stays in the module.
Run with: celery --app app.worker:celery_app worker
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

from celery import Celery
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.configuration import get_settings
from app.core.database import background_session_factory
from app.modules.audit_logs.dependencies import get_audit_log_repository, get_audit_log_service
from app.modules.auth.dependencies import get_auth_repository, get_auth_service
from app.modules.instances.dependencies import get_instance_repository, get_instance_service
from app.modules.instances.service import (
    CREATE_INSTANCE_JOB,
    DELETE_INSTANCE_JOB,
    SCHEDULED_CHECKS_JOB,
    START_INSTANCE_JOB,
    STOP_INSTANCE_JOB,
    UPDATE_OPEN_PORTS_JOB,
    UPDATE_SSH_KEYS_JOB,
    InstanceService,
)
from app.modules.nodes.dependencies import get_node_repository, get_node_service
from app.modules.roles.dependencies import get_role_repository, get_role_service
from app.modules.ssh_keys.dependencies import get_ssh_key_repository, get_ssh_key_service
from app.modules.users.dependencies import get_user_repository, get_user_service

settings = get_settings()

SECONDS_BETWEEN_SCHEDULED_CHECKS = 60.0

celery_app = Celery("trinity", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    # A job is removed from the queue only after it finished, so a worker crash does not lose it.
    task_acks_late=True,
    # Jobs can take many minutes; a worker takes one at a time so others are not stuck behind it.
    worker_prefetch_multiplier=1,
    # The celery-beat container sends these on a timer; a worker runs them like any other job.
    beat_schedule={
        "scheduled-checks-every-minute": {"task": SCHEDULED_CHECKS_JOB, "schedule": SECONDS_BETWEEN_SCHEDULED_CHECKS},
    },
)


def build_instance_service(database_session: AsyncSession) -> InstanceService:
    """The same wiring FastAPI does for a request, done by hand for a background job."""
    audit_log_service = get_audit_log_service(get_audit_log_repository(database_session))
    role_service = get_role_service(get_role_repository(database_session), audit_log_service)
    auth_service = get_auth_service(get_auth_repository(settings), settings)
    user_service = get_user_service(
        get_user_repository(database_session), role_service, auth_service, audit_log_service
    )
    return get_instance_service(
        get_instance_repository(database_session),
        get_node_service(get_node_repository(database_session), audit_log_service),
        get_ssh_key_service(get_ssh_key_repository(database_session)),
        user_service,
        role_service,
        audit_log_service,
        settings,
    )


def run_instance_job(
    job: Callable[[InstanceService, uuid.UUID], Awaitable[None]], instance_id: str
) -> None:
    async def run() -> None:
        async with background_session_factory() as database_session:
            await job(build_instance_service(database_session), uuid.UUID(instance_id))
            await database_session.commit()

    asyncio.run(run())


@celery_app.task(name=CREATE_INSTANCE_JOB)
def create_instance(instance_id: str) -> None:
    run_instance_job(InstanceService.run_create_job, instance_id)


@celery_app.task(name=START_INSTANCE_JOB)
def start_instance(instance_id: str) -> None:
    run_instance_job(InstanceService.run_start_job, instance_id)


@celery_app.task(name=STOP_INSTANCE_JOB)
def stop_instance(instance_id: str) -> None:
    run_instance_job(InstanceService.run_stop_job, instance_id)


@celery_app.task(name=DELETE_INSTANCE_JOB)
def delete_instance(instance_id: str) -> None:
    run_instance_job(InstanceService.run_delete_job, instance_id)


@celery_app.task(name=UPDATE_SSH_KEYS_JOB)
def update_ssh_keys(instance_id: str) -> None:
    run_instance_job(InstanceService.run_update_ssh_keys_job, instance_id)


@celery_app.task(name=UPDATE_OPEN_PORTS_JOB)
def update_open_ports(instance_id: str) -> None:
    run_instance_job(InstanceService.run_update_open_ports_job, instance_id)


@celery_app.task(name=SCHEDULED_CHECKS_JOB)
def run_scheduled_checks() -> None:
    """Every minute: Macs without heartbeats become offline; expired instances and those of disabled users are handled."""

    async def run() -> None:
        async with background_session_factory() as database_session:
            audit_log_service = get_audit_log_service(get_audit_log_repository(database_session))
            node_service = get_node_service(get_node_repository(database_session), audit_log_service)
            await node_service.mark_silent_nodes_offline()
            await build_instance_service(database_session).run_scheduled_checks()
            await database_session.commit()

    asyncio.run(run())
