"""Admin › Audit log: who did what, newest first, filters, pages, and no secrets in it."""

from tests.conftest import authorization_headers

AUDIT_LOGS_URL = "/api/audit-logs"


async def create_roles(client, admin, names: list[str]) -> None:
    for name in names:
        await client.post("/api/roles", json={"name": name}, headers=authorization_headers(admin))


async def test_employee_cannot_read_the_audit_log(client, employee):
    response = await client.get(AUDIT_LOGS_URL, headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_entries_are_newest_first_with_who_did_it(client, admin):
    await create_roles(client, admin, ["first", "second"])

    response = await client.get(AUDIT_LOGS_URL, headers=authorization_headers(admin))

    entries = response.json()["entries"]
    assert [entry["target_name"] for entry in entries] == ["second", "first"]
    assert entries[0]["action"] == "role.created"
    assert entries[0]["actor_email"] == admin.email


async def test_entries_can_be_filtered_by_what_they_are_about(client, admin, employee):
    await create_roles(client, admin, ["contractor"])
    await client.post(f"/api/users/{employee.id}/disable", headers=authorization_headers(admin))

    response = await client.get(f"{AUDIT_LOGS_URL}?target_type=user", headers=authorization_headers(admin))

    assert [entry["action"] for entry in response.json()["entries"]] == ["user.disabled"]


async def test_pages_go_back_in_time_without_gaps(client, admin):
    await create_roles(client, admin, ["one", "two", "three"])

    first_page = (await client.get(f"{AUDIT_LOGS_URL}?limit=2", headers=authorization_headers(admin))).json()
    second_page = (
        await client.get(
            f"{AUDIT_LOGS_URL}?limit=2&before={first_page['next_before']}", headers=authorization_headers(admin)
        )
    ).json()

    assert [entry["target_name"] for entry in first_page["entries"]] == ["three", "two"]
    assert [entry["target_name"] for entry in second_page["entries"]] == ["one"]
    assert second_page["next_before"] is None


async def test_changes_record_the_old_and_new_value(client, admin, get_role):
    employee_role = await get_role("employee")
    await client.patch(
        f"/api/roles/{employee_role.id}", json={"instance_lifetime_in_days": 14}, headers=authorization_headers(admin)
    )

    response = await client.get(f"{AUDIT_LOGS_URL}?target_type=role", headers=authorization_headers(admin))

    assert response.json()["entries"][0]["details"] == {"instance_lifetime_in_days": {"from": 30, "to": 14}}


async def test_agent_token_of_a_new_mac_is_never_logged(client, admin):
    registered = await client.post(
        "/api/nodes",
        json={"name": "mac-studio-1", "agent_url": "http://192.168.1.21:7070", "public_address": "192.168.1.21"},
        headers=authorization_headers(admin),
    )
    agent_token = registered.json()["agent_token"]

    response = await client.get(f"{AUDIT_LOGS_URL}?target_type=node", headers=authorization_headers(admin))

    assert response.json()["entries"][0]["action"] == "node.registered"
    assert agent_token not in response.text
