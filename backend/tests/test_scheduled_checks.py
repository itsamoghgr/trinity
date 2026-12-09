"""The checks celery-beat runs every minute: silent Macs go offline, expired instances are stopped
and later deleted, and instances of disabled people are stopped."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.modules.audit_logs.models import AuditLogEntry
from app.modules.users.models import UserStatus


async def run_scheduled_checks(background_instance_service, database_session) -> None:
    """As the worker does it: run the checks, then commit, which is when the jobs are sent."""
    await background_instance_service.run_scheduled_checks()
    await database_session.commit()


async def automatic_audit_entries(database_session) -> list[tuple[str, dict]]:
    entries = await database_session.scalars(
        select(AuditLogEntry).where(AuditLogEntry.actor_user_id.is_(None)).order_by(AuditLogEntry.id)
    )
    return [(entry.action, entry.details) for entry in entries]


async def test_instance_that_has_not_expired_is_left_alone(
    employee, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    instance = await make_instance(employee, await make_node(), expires_at=datetime.now(UTC) + timedelta(days=3))

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "running"
    assert queued_jobs == []


async def test_expired_running_instance_is_stopped(
    employee, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    instance = await make_instance(employee, await make_node(), expires_at=datetime.now(UTC) - timedelta(hours=1))

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "stopping"
    assert queued_jobs == [("instances.stop_instance", str(instance.id))]
    assert await automatic_audit_entries(database_session) == [
        ("instance.automatically_stopped", {"reason": "expired", "owner_user_id": str(employee.id)})
    ]


async def test_expired_instance_is_deleted_after_the_grace_period(
    employee, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    # The employee role keeps expired instances for 7 days before deleting them.
    instance = await make_instance(
        employee, await make_node(), status="stopped", expires_at=datetime.now(UTC) - timedelta(days=8)
    )

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "deleting"
    assert queued_jobs == [("instances.delete_instance", str(instance.id))]


async def test_expired_stopped_instance_waits_during_the_grace_period(
    employee, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    instance = await make_instance(
        employee, await make_node(), status="stopped", expires_at=datetime.now(UTC) - timedelta(days=2)
    )

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "stopped"
    assert queued_jobs == []


async def test_busy_instance_is_checked_again_next_minute(
    employee, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    instance = await make_instance(
        employee, await make_node(), status="creating", expires_at=datetime.now(UTC) - timedelta(days=8)
    )

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "creating"
    assert queued_jobs == []


async def test_running_instance_of_a_disabled_person_is_stopped(
    make_user, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    person_who_left = await make_user(status=UserStatus.DISABLED)
    instance = await make_instance(person_who_left, await make_node())

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "stopping"
    assert queued_jobs == [("instances.stop_instance", str(instance.id))]
    assert await automatic_audit_entries(database_session) == [
        ("instance.automatically_stopped", {"reason": "owner disabled", "owner_user_id": str(person_who_left.id)})
    ]


async def test_mac_without_heartbeats_is_marked_offline(make_node, background_node_service, database_session):
    silent_node = await make_node("mac-studio-1", last_heartbeat_at=datetime.now(UTC) - timedelta(minutes=2))
    await make_node("mac-studio-2")

    offline_node_names = await background_node_service.mark_silent_nodes_offline()

    await database_session.refresh(silent_node)
    assert offline_node_names == ["mac-studio-1"]
    assert silent_node.status == "offline"


async def test_instance_stuck_after_a_lost_job_is_marked_failed(
    employee, make_node, make_instance, background_instance_service, database_session, queued_jobs
):
    instance = await make_instance(employee, await make_node(), status="creating")
    instance.status_changed_at = datetime.now(UTC) - timedelta(minutes=45)
    await database_session.commit()

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "failed"
    assert "while it was creating" in instance.failure_message
    assert queued_jobs == []
    assert await automatic_audit_entries(database_session) == [
        ("instance.automatically_failed", {"reason": "stuck while creating", "owner_user_id": str(employee.id)})
    ]


async def test_instance_still_within_its_time_is_not_marked_stuck(
    employee, make_node, make_instance, background_instance_service, database_session
):
    instance = await make_instance(employee, await make_node(), status="creating")
    instance.status_changed_at = datetime.now(UTC) - timedelta(minutes=25)
    await database_session.commit()

    await run_scheduled_checks(background_instance_service, database_session)

    await database_session.refresh(instance)
    assert instance.status == "creating"
