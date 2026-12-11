"""People's own accounts on the Macs: who gets one (mac_accounts.use), asking for it, the plan the Macs follow,
the keys sshd gets at each login, and locking then deleting accounts of people who lost access."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.modules.audit_logs.models import AuditLogEntry
from app.modules.mac_accounts.service import username_from_email
from app.modules.users.models import UserStatus
from tests.conftest import authorization_headers

MAC_ACCOUNTS_URL = "/api/mac-accounts"


@pytest.fixture
def make_mac(make_node):
    """A Mac, as plain values: the saved row expires after each request, and reading it again then fails."""

    async def create_mac(*arguments, **changes) -> SimpleNamespace:
        node = await make_node(*arguments, **changes)
        return SimpleNamespace(id=node.id, name=node.name, public_address=node.public_address, agent_token=node.agent_token)

    return create_mac


def agent_headers(node) -> dict[str, str]:
    return {"Authorization": f"Bearer {node.agent_token}"}


async def sync(client, node, accounts: list[dict] | None = None, problem: str | None = None) -> dict[str, dict]:
    """What the Mac is told, by username."""
    response = await client.put(
        f"{MAC_ACCOUNTS_URL}/sync",
        params={"node_id": str(node.id)},
        json={"accounts": accounts or [], "problem": problem},
        headers=agent_headers(node),
    )
    assert response.status_code == 200, response.text
    return {account["username"]: account for account in response.json()["accounts"]}


async def authorized_keys(client, node, username: str) -> str:
    response = await client.get(
        f"{MAC_ACCOUNTS_URL}/authorized-keys",
        params={"node_id": str(node.id), "username": username},
        headers=agent_headers(node),
    )
    assert response.status_code == 200, response.text
    return response.text


async def ask_and_approve(client, admin_headers, person_headers) -> None:
    request = await client.post(f"{MAC_ACCOUNTS_URL}/requests", json={"reason": "MLX on the GPU"}, headers=person_headers)
    assert request.status_code == 201, request.text
    approved = await client.post(f"{MAC_ACCOUNTS_URL}/requests/{request.json()['id']}/approve", headers=admin_headers)
    assert approved.status_code == 200, approved.text


def test_usernames_come_from_the_email():
    assert username_from_email("Amogh.Ramagiri@kyndryl.com") == "amogh.ramagiri"
    assert username_from_email("o'brien+lab@x.com") == "obrienlab"
    assert username_from_email("...a--b__c..@x.com") == "a-b_c"
    assert username_from_email("2fast@x.com") == "user2fast"
    assert username_from_email("a-very-long-name-that-goes-on@x.com") == "a-very-long-name-tha"


async def test_people_with_the_permission_get_an_account_named_after_their_email(client, make_user, make_mac):
    admin = await make_user("admin", email="Amogh.Ramagiri@trinity.test")
    mac = await make_mac()

    my_access = (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=authorization_headers(admin))).json()

    assert my_access["has_access"] is True
    assert my_access["username"] == "amogh.ramagiri"
    assert my_access["account_status"] == "active"
    assert [(listed["name"], listed["address"], listed["account_state"]) for listed in my_access["macs"]] == [
        (mac.name, mac.public_address, None)
    ]
    planned = await sync(client, mac)
    assert planned == {"amogh.ramagiri": {"username": "amogh.ramagiri", "full_name": "Test Admin", "state": "active"}}


async def test_employees_have_no_access_until_a_request_is_approved(client, admin, make_user, make_mac):
    employee = await make_user(email="dana@trinity.test")
    mac = await make_mac()
    employee_headers = authorization_headers(employee)
    admin_headers = authorization_headers(admin)
    assert (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=employee_headers)).json() == {
        "has_access": False,
        "username": None,
        "account_status": None,
        "files_deleted_after": None,
        "macs": [],
        "latest_request": None,
    }
    assert "dana" not in await sync(client, mac)

    request = await client.post(f"{MAC_ACCOUNTS_URL}/requests", json={"reason": "GPU"}, headers=employee_headers)
    again = await client.post(f"{MAC_ACCOUNTS_URL}/requests", json={}, headers=employee_headers)
    waiting = (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=employee_headers)).json()

    assert request.status_code == 201
    assert again.status_code == 409
    assert waiting["latest_request"]["status"] == "pending"
    assert waiting["latest_request"]["reason"] == "GPU"

    approved = await client.post(f"{MAC_ACCOUNTS_URL}/requests/{request.json()['id']}/approve", headers=admin_headers)
    my_access = (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=employee_headers)).json()

    assert approved.json()["status"] == "approved"
    assert my_access["has_access"] is True
    assert my_access["username"] == "dana"
    assert (await sync(client, mac))["dana"]["state"] == "active"


async def test_only_managers_see_and_decide_requests(client, admin, employee):
    employee_headers = authorization_headers(employee)
    employee_email = employee.email
    admin_headers = authorization_headers(admin)
    request = await client.post(f"{MAC_ACCOUNTS_URL}/requests", json={}, headers=employee_headers)
    request_url = f"{MAC_ACCOUNTS_URL}/requests/{request.json()['id']}"

    as_employee = await client.get(f"{MAC_ACCOUNTS_URL}/requests", headers=employee_headers)
    approve_own = await client.post(f"{request_url}/approve", headers=employee_headers)
    as_admin = await client.get(f"{MAC_ACCOUNTS_URL}/requests", headers=admin_headers)
    rejected = await client.post(f"{request_url}/reject", headers=admin_headers)
    rejected_again = await client.post(f"{request_url}/reject", headers=admin_headers)

    assert as_employee.status_code == 403
    assert approve_own.status_code == 403
    assert [listed["email"] for listed in as_admin.json()] == [employee_email]
    assert rejected.json()["status"] == "rejected"
    assert rejected_again.status_code == 409
    my_access = (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=employee_headers)).json()
    assert my_access["has_access"] is False
    assert my_access["latest_request"]["status"] == "rejected"


async def test_people_who_have_access_cannot_ask_for_it(client, admin):
    response = await client.post(f"{MAC_ACCOUNTS_URL}/requests", json={}, headers=authorization_headers(admin))

    assert response.status_code == 409


async def test_sshd_gets_the_persons_portal_keys_only_while_they_have_access(
    client, admin, make_user, make_mac, add_ssh_key
):
    employee = await make_user(email="dana@trinity.test")
    outsider = await make_user(email="eve@trinity.test")
    await add_ssh_key(employee)
    await add_ssh_key(outsider)
    mac = await make_mac()
    await ask_and_approve(client, authorization_headers(admin), authorization_headers(employee))
    await sync(client, mac)

    keys = await authorized_keys(client, mac, "dana")
    nobody = await authorized_keys(client, mac, "eve")
    unknown = await authorized_keys(client, mac, "panda")

    assert keys.startswith("ssh-ed25519 ") and keys.endswith("\n") and keys.count("\n") == 1
    assert nobody == ""
    assert unknown == ""


async def test_the_agent_token_must_match_the_mac(client, make_mac):
    mac = await make_mac()
    other_mac = await make_mac("mac-studio-2")

    sync_answer = await client.put(
        f"{MAC_ACCOUNTS_URL}/sync", params={"node_id": str(mac.id)}, json={"accounts": []}, headers=agent_headers(other_mac)
    )
    keys_answer = await client.get(
        f"{MAC_ACCOUNTS_URL}/authorized-keys", params={"node_id": str(mac.id), "username": "x"}, headers={}
    )

    assert sync_answer.status_code == 401
    assert keys_answer.status_code == 401


async def test_taking_access_away_locks_the_account_then_deletes_it_after_30_days(
    client, admin, make_user, make_mac, add_ssh_key
):
    employee = await make_user(email="dana@trinity.test")
    await add_ssh_key(employee)
    mac = await make_mac()
    admin_headers = authorization_headers(admin)
    employee_headers = authorization_headers(employee)
    await ask_and_approve(client, admin_headers, employee_headers)
    await sync(client, mac)
    overview = (await client.get(MAC_ACCOUNTS_URL, headers=admin_headers)).json()
    account_id = next(account["id"] for account in overview["accounts"] if account["username"] == "dana")

    too_early = await client.post(f"{MAC_ACCOUNTS_URL}/{account_id}/delete-files", headers=admin_headers)
    taken = await client.post(f"{MAC_ACCOUNTS_URL}/{account_id}/take-away-access", headers=admin_headers)
    planned = await sync(client, mac)
    my_access = (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=employee_headers)).json()

    assert too_early.status_code == 409
    assert taken.status_code == 204
    assert planned["dana"]["state"] == "locked"
    assert await authorized_keys(client, mac, "dana") == ""
    assert my_access["has_access"] is False
    assert my_access["account_status"] == "locked"
    files_deleted_after = datetime.fromisoformat(my_access["files_deleted_after"])
    assert abs(files_deleted_after - (datetime.now(UTC) + timedelta(days=30))) < timedelta(minutes=1)

    deleted = await client.post(f"{MAC_ACCOUNTS_URL}/{account_id}/delete-files", headers=admin_headers)

    assert deleted.status_code == 204
    assert (await sync(client, mac))["dana"]["state"] == "deleted"


async def test_a_permission_from_the_role_is_taken_away_with_a_deny(client, admin, make_user, make_mac):
    admin_headers = authorization_headers(admin)
    await client.post(
        "/api/roles", json={"name": "researcher", "permission_keys": ["mac_accounts.use"]}, headers=admin_headers
    )
    researcher = await make_user("researcher", email="rae@trinity.test")
    researcher_id = researcher.id
    mac = await make_mac()
    assert (await sync(client, mac))["rae"]["state"] == "active"
    account_id = next(
        account["id"]
        for account in (await client.get(MAC_ACCOUNTS_URL, headers=admin_headers)).json()["accounts"]
        if account["username"] == "rae"
    )

    await client.post(f"{MAC_ACCOUNTS_URL}/{account_id}/take-away-access", headers=admin_headers)
    permissions = (
        await client.get(f"/api/users/{researcher_id}/effective-permissions", headers=admin_headers)
    ).json()

    assert "mac_accounts.use" not in permissions["effective_permission_keys"]
    assert {"permission_key": "mac_accounts.use", "effect": "deny"} in permissions["overrides"]
    assert (await sync(client, mac))["rae"]["state"] == "locked"


async def test_admins_cannot_lose_access(client, admin, make_user, make_mac):
    admin_headers = authorization_headers(admin)
    await make_user("admin", email="ada@trinity.test")
    await sync(client, await make_mac())
    account_id = next(
        account["id"]
        for account in (await client.get(MAC_ACCOUNTS_URL, headers=admin_headers)).json()["accounts"]
        if account["username"] == "ada"
    )

    response = await client.post(f"{MAC_ACCOUNTS_URL}/{account_id}/take-away-access", headers=admin_headers)

    assert response.status_code == 409
    assert "Admins always have every permission" in response.json()["detail"]


async def test_disabled_people_are_locked_and_come_back_with_the_same_username(
    client, admin, make_user, make_mac, database_session
):
    other_admin = await make_user("admin", email="ada@trinity.test")
    mac = await make_mac()
    assert (await sync(client, mac))["ada"]["state"] == "active"

    other_admin.status = UserStatus.DISABLED.value
    await database_session.commit()
    assert (await sync(client, mac))["ada"]["state"] == "locked"

    other_admin.status = UserStatus.ACTIVE.value
    await database_session.commit()
    planned = await sync(client, mac)
    assert planned["ada"]["state"] == "active"
    assert [username for username in planned if username.startswith("ada")] == ["ada"]


async def test_a_taken_username_gets_a_number_and_the_macs_own_users_are_never_taken(
    client, admin, make_user, make_mac
):
    await make_mac(backup_copy_username="panda")
    await make_user("admin", email="sam@trinity.test")
    await make_user("admin", email="sam@elsewhere.test")
    await make_user("admin", email="panda@trinity.test")
    await make_user("admin", email="root@trinity.test")
    mac = await make_mac("mac-studio-2")

    planned = await sync(client, mac)

    assert {"sam", "sam2", "panda2", "root2"} <= set(planned)
    assert "panda" not in planned
    assert "root" not in planned


async def test_the_macs_report_shows_up_for_managers(client, admin, make_user, make_mac):
    await make_user("admin", email="ada@trinity.test")
    sam = await make_user("admin", email="sam@trinity.test")
    sam_headers = authorization_headers(sam)
    mac = await make_mac()
    await sync(client, mac)

    await sync(
        client,
        mac,
        accounts=[
            {"username": "ada", "state": "active", "memory_in_megabytes": 2048, "disk_in_megabytes": 512},
            {"username": "made-by-hand", "state": "active"},
            {"username": "sam", "state": "missing", "problem": "Could not create the account: taken"},
        ],
    )
    overview = (await client.get(MAC_ACCOUNTS_URL, headers=authorization_headers(admin))).json()

    ada = next(account for account in overview["accounts"] if account["username"] == "ada")
    assert [(on_mac["node_name"], on_mac["state"], on_mac["memory_in_megabytes"]) for on_mac in ada["on_macs"]] == [
        (mac.name, "active", 2048)
    ]
    assert [(listed["node_name"], listed["problem"]) for listed in overview["macs"]] == [(mac.name, None)]
    sams_page = (await client.get(f"{MAC_ACCOUNTS_URL}/me", headers=sam_headers)).json()
    assert [(listed["account_state"], listed["problem"]) for listed in sams_page["macs"]] == [
        ("missing", "Could not create the account: taken")
    ]

    await sync(client, mac, problem="setup-mac.sh node has not set up accounts on this Mac yet.")
    overview = (await client.get(MAC_ACCOUNTS_URL, headers=authorization_headers(admin))).json()
    assert overview["macs"][0]["problem"].startswith("setup-mac.sh")
    assert next(account for account in overview["accounts"] if account["username"] == "ada")["on_macs"] == []


async def test_everything_is_in_the_audit_log(client, admin, make_user, make_mac, database_session):
    employee = await make_user(email="dana@trinity.test")
    await ask_and_approve(client, authorization_headers(admin), authorization_headers(employee))
    await sync(client, await make_mac())

    actions = set(await database_session.scalars(select(AuditLogEntry.action)))

    assert {
        "mac_access_request.submitted",
        "mac_access_request.approved",
        "mac_account.created",
        "user.permissions_changed",
    } <= actions
