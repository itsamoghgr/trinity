"""Admin › Users: inviting, disabling, roles, the last-admin rule, limits and permission changes for one person."""

import pytest
from sqlalchemy import select

from app.core.errors import ConflictError
from app.modules.audit_logs.models import AuditLogEntry
from tests.conftest import TEST_FIRST_ADMIN_SETUP_CODE, authorization_headers

USERS_URL = "/api/users"


# ── Inviting ─────────────────────────────────────────────────────────────────


async def test_admin_invites_a_person_and_gets_a_link(client, admin, get_role, database_session):
    employee_role = await get_role("employee")

    response = await client.post(
        USERS_URL,
        json={"email": "  New.Person@Trinity.test ", "full_name": "New Person", "role_id": str(employee_role.id)},
        headers=authorization_headers(admin),
    )

    assert response.status_code == 201
    invite = response.json()
    assert invite["user"]["email"] == "new.person@trinity.test"
    assert invite["user"]["status"] == "invited"
    assert invite["user"]["role_name"] == "employee"
    assert invite["invite_link"].startswith("http://trinity.test/auth/v1/verify?type=invite")
    logged_actions = await database_session.scalars(
        select(AuditLogEntry.action).where(AuditLogEntry.target_name == "new.person@trinity.test")
    )
    assert list(logged_actions) == ["user.invited"]


async def test_inviting_an_existing_email_is_refused(client, admin, employee):
    response = await client.post(
        USERS_URL,
        json={"email": employee.email, "full_name": "Again", "role_id": str(employee.role_id)},
        headers=authorization_headers(admin),
    )

    assert response.status_code == 409


async def test_employee_cannot_see_the_user_list(client, employee):
    response = await client.get(USERS_URL, headers=authorization_headers(employee))

    assert response.status_code == 403


# ── Disabling ────────────────────────────────────────────────────────────────


async def test_disabling_a_person_bans_their_login(client, admin, employee, fake_auth_repository):
    response = await client.post(f"{USERS_URL}/{employee.id}/disable", headers=authorization_headers(admin))

    assert response.status_code == 200
    assert response.json()["status"] == "disabled"
    assert fake_auth_repository.updates_by_user_id[employee.id] == [{"ban_duration": "876000h"}]


async def test_enabling_a_person_lifts_the_ban(client, admin, employee, fake_auth_repository):
    await client.post(f"{USERS_URL}/{employee.id}/disable", headers=authorization_headers(admin))

    response = await client.post(f"{USERS_URL}/{employee.id}/enable", headers=authorization_headers(admin))

    assert response.json()["status"] == "active"
    assert fake_auth_repository.updates_by_user_id[employee.id][-1] == {"ban_duration": "none"}


async def test_disabling_is_undone_when_supabase_auth_fails(client, admin, employee, fake_auth_repository):
    fake_auth_repository.refuse_bans = True
    # Read before the request: its rollback makes the loaded objects stale.
    employee_url = f"{USERS_URL}/{employee.id}"
    admin_headers = authorization_headers(admin)

    response = await client.post(f"{employee_url}/disable", headers=admin_headers)

    assert response.status_code == 502
    fake_auth_repository.refuse_bans = False
    user_after = await client.get(employee_url, headers=admin_headers)
    assert user_after.status_code == 200, user_after.text
    assert user_after.json()["status"] == "active"


async def test_nobody_can_disable_their_own_account(client, admin):
    response = await client.post(f"{USERS_URL}/{admin.id}/disable", headers=authorization_headers(admin))

    assert response.status_code == 409


async def test_the_last_admin_cannot_be_moved_to_another_role(client, admin, get_role):
    employee_role = await get_role("employee")

    response = await client.patch(
        f"{USERS_URL}/{admin.id}/role", json={"role_id": str(employee_role.id)}, headers=authorization_headers(admin)
    )

    assert response.status_code == 409
    assert "last admin" in response.json()["detail"]


async def test_an_admin_can_step_down_when_there_is_another(client, admin, make_user, get_role):
    await make_user("admin")
    employee_role = await get_role("employee")

    response = await client.patch(
        f"{USERS_URL}/{admin.id}/role", json={"role_id": str(employee_role.id)}, headers=authorization_headers(admin)
    )

    assert response.status_code == 200
    assert response.json()["role_name"] == "employee"


async def test_new_link_for_an_active_person_is_a_password_reset(client, admin, employee):
    response = await client.post(f"{USERS_URL}/{employee.id}/invite-link", headers=authorization_headers(admin))

    assert response.status_code == 200
    assert "type=recovery" in response.json()["invite_link"]


async def test_first_admin_command_refuses_a_second_first_admin(admin, background_instance_service):
    user_service = background_instance_service.user_service

    with pytest.raises(ConflictError, match="already exists"):
        await user_service.create_first_admin("another@trinity.test", "Another Admin")


# ── Limits (quotas) ──────────────────────────────────────────────────────────
# Order: the person's "No limits" switch, then the person's own numbers, then the role's switch, then the role's numbers.


async def test_without_changes_the_role_limits_apply(client, employee):
    response = await client.get(f"{USERS_URL}/me/quota", headers=authorization_headers(employee))

    assert response.json()["effective"] == {
        "maximum_instances": 3,
        "maximum_cpu_cores": 8,
        "maximum_memory_in_gigabytes": 16,
        "maximum_disk_in_gigabytes": 200,
    }


async def test_own_numbers_beat_the_role_numbers(client, admin, employee):
    response = await client.put(
        f"{USERS_URL}/{employee.id}/quota",
        json={"maximum_instances": 10, "maximum_cpu_cores": None},
        headers=authorization_headers(admin),
    )

    effective = response.json()["effective"]
    assert effective["maximum_instances"] == 10
    assert effective["maximum_cpu_cores"] == 8


async def test_personal_no_limits_switch_beats_everything(client, admin, employee):
    response = await client.put(
        f"{USERS_URL}/{employee.id}/quota",
        json={"has_no_limits": True, "maximum_instances": 1},
        headers=authorization_headers(admin),
    )

    assert set(response.json()["effective"].values()) == {None}


async def test_role_no_limits_switch_still_lets_own_numbers_apply(client, admin, employee, get_role, database_session):
    employee_role = await get_role("employee")
    employee_role.has_no_limits = True
    await database_session.flush()

    response = await client.put(
        f"{USERS_URL}/{employee.id}/quota", json={"maximum_instances": 2}, headers=authorization_headers(admin)
    )

    effective = response.json()["effective"]
    assert effective["maximum_instances"] == 2
    assert effective["maximum_memory_in_gigabytes"] is None


# ── Permission changes for one person ────────────────────────────────────────


async def test_granting_a_permission_opens_the_page(client, admin, employee):
    await client.put(
        f"{USERS_URL}/{employee.id}/permission-overrides",
        json={"overrides": [{"permission_key": "users.view", "effect": "grant"}]},
        headers=authorization_headers(admin),
    )

    response = await client.get(USERS_URL, headers=authorization_headers(employee))

    assert response.status_code == 200


async def test_denying_a_permission_takes_it_away(client, admin, employee):
    response = await client.put(
        f"{USERS_URL}/{employee.id}/permission-overrides",
        json={"overrides": [{"permission_key": "instances.create", "effect": "deny"}]},
        headers=authorization_headers(admin),
    )

    assert "instances.create" not in response.json()["effective_permission_keys"]


async def test_nobody_can_change_their_own_permissions(client, admin):
    response = await client.put(
        f"{USERS_URL}/{admin.id}/permission-overrides", json={"overrides": []}, headers=authorization_headers(admin)
    )

    assert response.status_code == 409


async def test_admins_always_keep_every_permission(client, admin, make_user):
    other_admin = await make_user("admin")
    await client.put(
        f"{USERS_URL}/{other_admin.id}/permission-overrides",
        json={"overrides": [{"permission_key": "users.manage", "effect": "deny"}]},
        headers=authorization_headers(admin),
    )

    response = await client.get(f"{USERS_URL}/me", headers=authorization_headers(other_admin))

    assert "users.manage" in response.json()["permission_keys"]


async def test_a_person_cannot_grant_what_they_do_not_have(client, employee, make_user):
    user_manager = await make_user()
    await client.put(
        f"{USERS_URL}/{user_manager.id}/permission-overrides",
        json={"overrides": [{"permission_key": "users.manage", "effect": "grant"}]},
        headers=authorization_headers(await make_user("admin")),
    )

    response = await client.put(
        f"{USERS_URL}/{employee.id}/permission-overrides",
        json={"overrides": [{"permission_key": "nodes.manage", "effect": "grant"}]},
        headers=authorization_headers(user_manager),
    )

    assert response.status_code == 403


# ── First admin, from the setup page ─────────────────────────────────────────


def first_admin_form(setup_code: str = TEST_FIRST_ADMIN_SETUP_CODE) -> dict:
    return {
        "setup_code": setup_code,
        "full_name": "Amogh Admin",
        "email": "First.Admin@Trinity.test",
        "password": "a-long-enough-password",
    }


async def test_fresh_trinity_needs_a_first_admin(client):
    response = await client.get(f"{USERS_URL}/first-admin")

    assert response.json() == {"is_needed": True}


async def test_first_admin_is_created_active_with_their_password(client, fake_auth_repository):
    response = await client.post(f"{USERS_URL}/first-admin", json=first_admin_form())

    assert response.status_code == 201
    first_admin = response.json()
    assert first_admin["email"] == "first.admin@trinity.test"
    assert first_admin["full_name"] == "Amogh Admin"
    assert first_admin["role_name"] == "admin"
    assert first_admin["status"] == "active"
    assert fake_auth_repository.passwords_by_email["first.admin@trinity.test"] == "a-long-enough-password"
    status_after = await client.get(f"{USERS_URL}/first-admin")
    assert status_after.json() == {"is_needed": False}


async def test_first_admin_needs_the_setup_code(client):
    response = await client.post(f"{USERS_URL}/first-admin", json=first_admin_form("a-guessed-code"))

    assert response.status_code == 403
    assert (await client.get(f"{USERS_URL}/first-admin")).json() == {"is_needed": True}


async def test_setup_page_stops_working_once_an_admin_exists(client, admin):
    response = await client.post(f"{USERS_URL}/first-admin", json=first_admin_form())

    assert response.status_code == 409
    assert "already has an admin" in response.json()["detail"]


async def test_first_admin_password_must_be_long_enough(client):
    form = first_admin_form() | {"password": "short"}

    response = await client.post(f"{USERS_URL}/first-admin", json=form)

    assert response.status_code == 422


async def test_first_admin_is_in_the_audit_log(client, database_session):
    created = await client.post(f"{USERS_URL}/first-admin", json=first_admin_form())

    entries = await database_session.scalars(
        select(AuditLogEntry).where(AuditLogEntry.action == "user.first_admin_created")
    )
    entry = entries.one()
    assert entry.actor_user_id is not None
    assert str(entry.actor_user_id) == created.json()["id"]
    assert entry.actor_email == "first.admin@trinity.test"
