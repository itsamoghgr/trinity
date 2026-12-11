"""Celery application: the entry point for background jobs, as app/main.py is for HTTP requests.

Each job only builds the service it needs and calls one of its methods; the logic stays in the module.
Every job's log lines carry its job_id, its job_name and the request_id of the request that queued it.
Run with: celery --app app.worker:celery_app worker
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

from typing import Any

from celery import Celery, Task
from celery.signals import before_task_publish, setup_logging, task_postrun, task_prerun
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.configuration import get_settings
from app.core.database import background_session_factory
from app.core.logging import bind_log_context, clear_log_context, configure_logging, get_request_id
from app.modules.audit_logs.dependencies import get_audit_log_repository, get_audit_log_service
from app.modules.auth.dependencies import get_auth_repository, get_auth_service
from app.modules.inference.dependencies import get_inference_repository, get_inference_service
from app.modules.inference.service import InferenceService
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
from app.modules.language_models.dependencies import get_language_model_repository, get_language_model_service
from app.modules.nodes.dependencies import get_node_repository, get_node_service
from app.modules.roles.dependencies import get_role_repository, get_role_service
from app.modules.ssh_keys.dependencies import get_ssh_key_repository, get_ssh_key_service
from app.modules.system_settings.dependencies import get_system_settings_repository, get_system_settings_service
from app.modules.users.dependencies import get_user_repository, get_user_service

settings = get_settings()

SECONDS_BETWEEN_SCHEDULED_CHECKS = 60.0
# Loaded language models are compared with exo's own state, and idle ones unloaded, this often.
SECONDS_BETWEEN_LANGUAGE_MODEL_CHECKS = 60.0
LANGUAGE_MODEL_CHECKS_JOB = "inference.run_scheduled_checks"
# The message header that carries the request id from the backend to the worker.
REQUEST_ID_JOB_HEADER = "trinity_request_id"

celery_app = Celery("trinity", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    # A job is removed from the queue only after it finished, so a worker crash does not lose it.
    task_acks_late=True,
    # Jobs can take many minutes; a worker takes one at a time so others are not stuck behind it.
    worker_prefetch_multiplier=1,
    # The celery-beat container sends these on a timer; a worker runs them like any other job.
    beat_schedule={
        "scheduled-checks-every-minute": {"task": SCHEDULED_CHECKS_JOB, "schedule": SECONDS_BETWEEN_SCHEDULED_CHECKS},
        "language-model-checks-every-minute": {
            "task": LANGUAGE_MODEL_CHECKS_JOB,
            "schedule": SECONDS_BETWEEN_LANGUAGE_MODEL_CHECKS,
        },
    },
)


@setup_logging.connect
def use_trinity_logging(**_: Any) -> None:
    """The worker and celery-beat log like the backend, instead of Celery's own format."""
    configure_logging()


@before_task_publish.connect
def send_request_id_with_job(headers: dict[str, Any], **_: Any) -> None:
    """Runs in the backend, when a request queues a job."""
    request_id = get_request_id()
    if request_id:
        headers[REQUEST_ID_JOB_HEADER] = request_id


@task_prerun.connect
def start_job_log_context(task_id: str, task: Task, **_: Any) -> None:
    clear_log_context()
    bind_log_context(job_id=task_id, job_name=task.name)
    request_id = task.request.get(REQUEST_ID_JOB_HEADER)
    if request_id:
        bind_log_context(request_id=request_id)


@task_postrun.connect
def end_job_log_context(**_: Any) -> None:
    clear_log_context()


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


def build_inference_service(database_session: AsyncSession) -> InferenceService:
    """The same wiring FastAPI does for a request, done by hand for a background job."""
    audit_log_service = get_audit_log_service(get_audit_log_repository(database_session))
    role_service = get_role_service(get_role_repository(database_session), audit_log_service)
    auth_service = get_auth_service(get_auth_repository(settings), settings)
    user_service = get_user_service(
        get_user_repository(database_session), role_service, auth_service, audit_log_service
    )
    node_service = get_node_service(get_node_repository(database_session), audit_log_service)
    system_settings_service = get_system_settings_service(
        get_system_settings_repository(database_session), audit_log_service
    )
    language_model_service = get_language_model_service(
        get_language_model_repository(database_session),
        node_service,
        user_service,
        system_settings_service,
        audit_log_service,
    )
    return get_inference_service(
        get_inference_repository(database_session, background_session_factory),
        language_model_service,
        node_service,
        system_settings_service,
        user_service,
        audit_log_service,
    )


@celery_app.task(name=LANGUAGE_MODEL_CHECKS_JOB)
def run_language_model_checks() -> None:
    """Every minute: loaded models follow exo's state; failed, lost and idle ones are unloaded."""

    async def run() -> None:
        async with background_session_factory() as database_session:
            await build_inference_service(database_session).run_scheduled_checks()
            await database_session.commit()

    asyncio.run(run())
