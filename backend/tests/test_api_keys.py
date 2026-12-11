"""API keys for the language model gateway: made by their owner, shown once, stored hashed, revoked by the
owner or by someone with language_models.manage."""

import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.modules.api_keys.models import ApiKey
from app.modules.audit_logs.models import AuditLogEntry
from tests.conftest import authorization_headers

API_KEYS_URL = "/api/api-keys"


async def make_key(client, headers, name: str = "VS Code", **changes) -> dict:
    response = await client.post(API_KEYS_URL, json={"name": name, **changes}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def make_user_with_permissions(client, admin, make_user, role_name: str, permission_keys: list[str]):
    await client.post(
        "/api/roles",
        json={"name": role_name, "permission_keys": permission_keys},
        headers=authorization_headers(admin),
    )
    return await make_user(role_name=role_name, email=f"{role_name.replace(' ', '-')}@trinity.test")


async def test_a_key_is_shown_once_and_only_its_hash_is_kept(client, employee, database_session):
    headers = authorization_headers(employee)

    created = await make_key(client, headers)

    key = created["key"]
    assert key.startswith("trinity_")
    assert len(key) > 40
    assert created["visible_prefix"] == key[:12]
    listed = (await client.get(API_KEYS_URL, headers=headers)).json()
    assert [listed_key["name"] for listed_key in listed] == ["VS Code"]
    assert "key" not in listed[0]
    stored = await database_session.scalar(select(ApiKey))
    assert stored.key_hash == hashlib.sha256(key.encode()).hexdigest()
    assert key not in str(stored.__dict__)


async def test_keys_expire_after_90_days_unless_chosen_otherwise(client, employee):
    headers = authorization_headers(employee)

    default = await make_key(client, headers, "default")
    month = await make_key(client, headers, "month", expires_in_days=30)
    never = await make_key(client, headers, "never", expires_in_days=None)
    odd = await client.post(API_KEYS_URL, json={"name": "odd", "expires_in_days": 12}, headers=headers)

    expected_default = datetime.now(UTC) + timedelta(days=90)
    assert abs(datetime.fromisoformat(default["expires_at"]) - expected_default) < timedelta(minutes=1)
    expected_month = datetime.now(UTC) + timedelta(days=30)
    assert abs(datetime.fromisoformat(month["expires_at"]) - expected_month) < timedelta(minutes=1)
    assert never["expires_at"] is None
    assert odd.status_code == 422


async def test_ten_keys_at_most(client, employee):
    headers = authorization_headers(employee)
    for number in range(10):
        await make_key(client, headers, f"key {number}")

    response = await client.post(API_KEYS_URL, json={"name": "one more"}, headers=headers)

    assert response.status_code == 409
    assert "at most 10" in response.json()["detail"]


async def test_people_see_only_their_own_keys(client, admin, employee):
    await make_key(client, authorization_headers(admin), "admin's")
    await make_key(client, authorization_headers(employee), "employee's")

    listed = (await client.get(API_KEYS_URL, headers=authorization_headers(employee))).json()
    everyone = await client.get(f"{API_KEYS_URL}/all", headers=authorization_headers(employee))

    assert [api_key["name"] for api_key in listed] == ["employee's"]
    assert everyone.status_code == 403


async def test_the_owner_revokes_a_key_and_it_is_audited(client, employee, database_session):
    headers = authorization_headers(employee)
    created = await make_key(client, headers)

    response = await client.delete(f"{API_KEYS_URL}/{created['id']}", headers=headers)

    assert response.status_code == 204
    assert (await client.get(API_KEYS_URL, headers=headers)).json() == []
    actions = list(await database_session.scalars(select(AuditLogEntry.action).order_by(AuditLogEntry.created_at)))
    assert actions[-2:] == ["api_key.created", "api_key.revoked"]


async def test_someone_elses_key_cannot_be_revoked(client, admin, employee, make_user):
    other_employee = await make_user(role_name="employee", email="other@trinity.test")
    created = await make_key(client, authorization_headers(employee))

    response = await client.delete(f"{API_KEYS_URL}/{created['id']}", headers=authorization_headers(other_employee))

    assert response.status_code == 404


async def test_an_admin_sees_and_revokes_anyones_key(client, admin, employee, database_session):
    employee_email = employee.email
    created = await make_key(client, authorization_headers(employee))

    everyone = (await client.get(f"{API_KEYS_URL}/all", headers=authorization_headers(admin))).json()
    response = await client.delete(f"{API_KEYS_URL}/{created['id']}", headers=authorization_headers(admin))

    assert [(api_key["name"], api_key["owner_full_name"]) for api_key in everyone] == [
        ("VS Code", employee.full_name)
    ]
    assert response.status_code == 204
    entry = await database_session.scalar(select(AuditLogEntry).where(AuditLogEntry.action == "api_key.revoked"))
    assert entry.details == {"owner": employee_email}


async def test_people_who_cannot_use_language_models_cannot_make_keys(client, admin, make_user):
    viewer = await make_user_with_permissions(client, admin, make_user, "instance viewer", ["instances.view_all"])

    response = await client.post(API_KEYS_URL, json={"name": "x"}, headers=authorization_headers(viewer))

    assert response.status_code == 403
