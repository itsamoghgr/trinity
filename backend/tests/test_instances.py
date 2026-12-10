"""Instances: creating one (keys, limits, choosing a Mac), who may see and change it,
the background jobs that drive the node-agent, and the Macs' heartbeats."""

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.instances import service as instance_service_module
from app.modules.instances.models import Instance
from app.modules.nodes.models import Node
from app.modules.users.models import UserStatus
from tests.conftest import (
    FAKE_VIRTUAL_MACHINE_IP_ADDRESS,
    TEST_NODE_JOIN_CODE,
    authorization_headers,
    make_ed25519_public_key,
)

INSTANCES_URL = "/api/instances"


def instance_request(image_id, name: str = "web-server", memory_in_gigabytes: int = 4) -> dict:
    return {
        "name": name,
        "image_id": str(image_id),
        "cpu_cores": 2,
        "memory_in_gigabytes": memory_in_gigabytes,
        "disk_in_gigabytes": 50,
    }


# ── Creating ─────────────────────────────────────────────────────────────────


async def test_creating_needs_an_ssh_key_first(client, employee, make_node, ubuntu_image):
    await make_node()

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 409
    assert "SSH public key" in response.json()["detail"]


async def test_creating_reserves_space_and_queues_the_job(
    client, employee, add_ssh_key, make_node, ubuntu_image, queued_jobs, database_session
):
    await add_ssh_key(employee)
    node = await make_node()

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id, name="Web-Server"), headers=authorization_headers(employee)
    )

    assert response.status_code == 202
    instance = response.json()
    assert instance["name"] == "web-server"
    assert instance["status"] == "pending"
    assert instance["node_name"] == "mac-studio-1"
    assert queued_jobs == [("instances.create_instance", instance["id"])]
    # Employees' instances expire after the role's 30 days.
    expires_at = datetime.fromisoformat(instance["expires_at"])
    assert timedelta(days=29) < expires_at - datetime.now(UTC) <= timedelta(days=30)
    await database_session.refresh(node)
    assert (node.allocated_cpu_cores, node.allocated_memory_in_gigabytes, node.allocated_disk_in_gigabytes) == (2, 4, 50)


async def test_admin_instances_never_expire(client, admin, add_ssh_key, make_node, ubuntu_image):
    await add_ssh_key(admin)
    await make_node()

    response = await client.post(INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(admin))

    assert response.json()["expires_at"] is None


async def test_two_instances_of_one_person_cannot_share_a_name(
    client, employee, add_ssh_key, make_node, ubuntu_image
):
    await add_ssh_key(employee)
    await make_node()
    await client.post(INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee))

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 409


async def test_creating_beyond_the_limit_is_refused(
    client, employee, add_ssh_key, make_node, make_instance, ubuntu_image
):
    await add_ssh_key(employee)
    node = await make_node()
    for _ in range(3):
        await make_instance(employee, node)

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 409
    assert "your limit is 3" in response.json()["detail"]


async def test_personal_no_limits_switch_lets_a_person_go_beyond(
    client, admin, employee, add_ssh_key, make_node, make_instance, ubuntu_image
):
    await add_ssh_key(employee)
    node = await make_node()
    for _ in range(3):
        await make_instance(employee, node)
    await client.put(
        f"/api/users/{employee.id}/quota", json={"has_no_limits": True}, headers=authorization_headers(admin)
    )

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 202


async def test_denied_create_permission_blocks_creating(client, admin, employee, add_ssh_key, make_node, ubuntu_image):
    await add_ssh_key(employee)
    await make_node()
    await client.put(
        f"/api/users/{employee.id}/permission-overrides",
        json={"overrides": [{"permission_key": "instances.create", "effect": "deny"}]},
        headers=authorization_headers(admin),
    )

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 403


# ── Choosing a Mac ───────────────────────────────────────────────────────────


async def test_the_mac_with_the_most_free_memory_is_chosen(client, employee, add_ssh_key, make_node, ubuntu_image):
    await add_ssh_key(employee)
    await make_node("mac-studio-1", total_memory_in_gigabytes=64)
    await make_node("mac-studio-2", total_memory_in_gigabytes=192)

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.json()["node_name"] == "mac-studio-2"


async def test_a_mac_without_recent_heartbeat_is_not_used(client, employee, add_ssh_key, make_node, ubuntu_image):
    await add_ssh_key(employee)
    await make_node(last_heartbeat_at=datetime.now(UTC) - timedelta(minutes=5))

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 409
    assert "No Mac has enough free capacity" in response.json()["detail"]


async def test_a_mac_in_maintenance_is_not_used(client, employee, add_ssh_key, make_node, ubuntu_image):
    await add_ssh_key(employee)
    await make_node(status="maintenance")

    response = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )

    assert response.status_code == 409


async def test_a_size_bigger_than_any_free_space_is_refused(
    client, admin, add_ssh_key, make_node, ubuntu_image
):
    await add_ssh_key(admin)
    # 64 GB minus the 8 GB the Mac keeps for itself leaves 56 GB.
    await make_node(total_memory_in_gigabytes=64)

    response = await client.post(
        INSTANCES_URL,
        json=instance_request(ubuntu_image.id, memory_in_gigabytes=60),
        headers=authorization_headers(admin),
    )

    assert response.status_code == 409


# ── Who may see and change an instance ───────────────────────────────────────


async def test_others_cannot_see_my_instance(client, employee, make_user, make_node, make_instance):
    instance = await make_instance(employee, await make_node())
    colleague = await make_user()

    response = await client.get(f"{INSTANCES_URL}/{instance.id}", headers=authorization_headers(colleague))

    assert response.status_code == 404


async def test_everyone_list_needs_the_view_all_permission(client, employee):
    response = await client.get(f"{INSTANCES_URL}?everyone=true", headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_admin_stops_someone_elses_instance(client, admin, employee, make_node, make_instance, queued_jobs):
    instance = await make_instance(employee, await make_node())

    response = await client.post(f"{INSTANCES_URL}/{instance.id}/stop", headers=authorization_headers(admin))

    assert response.status_code == 202
    assert response.json()["status"] == "stopping"
    assert queued_jobs == [("instances.stop_instance", str(instance.id))]


async def test_a_stopped_instance_cannot_be_stopped_again(client, employee, make_node, make_instance, queued_jobs):
    instance = await make_instance(employee, await make_node(), status="stopped")

    response = await client.post(f"{INSTANCES_URL}/{instance.id}/stop", headers=authorization_headers(employee))

    assert response.status_code == 409
    assert queued_jobs == []


async def test_an_expired_instance_cannot_be_started_again(client, employee, make_node, make_instance):
    instance = await make_instance(
        employee, await make_node(), status="stopped", expires_at=datetime.now(UTC) - timedelta(hours=1)
    )

    response = await client.post(f"{INSTANCES_URL}/{instance.id}/start", headers=authorization_headers(employee))

    assert response.status_code == 409
    assert "expired" in response.json()["detail"]


async def test_running_instance_shows_the_ssh_command_parts(client, employee, make_node, make_instance):
    node = await make_node()
    await make_instance(employee, node, status="running")

    listed = await client.get(INSTANCES_URL, headers=authorization_headers(employee))

    instance = listed.json()[0]
    # A private Mac: the portal says so, and the command is for use on that Mac itself (no jump).
    assert instance["instance_network"] == "private"
    assert instance["ssh_command"] == f"ssh {instance['ssh_username']}@{instance['ip_address']}"


async def test_instances_on_a_bridged_mac_are_reached_directly(client, employee, make_node, make_instance):
    node = await make_node()
    await make_instance(employee, node, status="running")
    await client.post(
        f"/api/nodes/{node.id}/heartbeat",
        json={**heartbeat_from(None), "instance_network": "bridged"},
        headers={"Authorization": f"Bearer {node.agent_token}"},
    )

    listed = await client.get(INSTANCES_URL, headers=authorization_headers(employee))

    instance = listed.json()[0]
    assert instance["ssh_command"] == f"ssh {instance['ssh_username']}@{instance['ip_address']}"
    assert instance["instance_network"] == "bridged"


async def test_an_unknown_instance_network_is_ignored(client, make_node):
    node = await make_node()

    response = await client.post(
        f"/api/nodes/{node.id}/heartbeat",
        json={**heartbeat_from(None), "instance_network": "something-new"},
        headers={"Authorization": f"Bearer {node.agent_token}"},
    )

    assert response.status_code == 200
    assert response.json()["instance_network"] == "private"


async def test_running_instance_shows_the_ssh_command(client, employee, make_node, make_instance):
    instance = await make_instance(employee, await make_node())

    response = await client.get(f"{INSTANCES_URL}/{instance.id}", headers=authorization_headers(employee))

    assert response.json()["ssh_command"] == f"ssh admin@{FAKE_VIRTUAL_MACHINE_IP_ADDRESS}"


# ── Background jobs (what the Celery worker runs) ────────────────────────────


async def test_create_job_builds_the_vm_and_marks_it_running(
    client, employee, add_ssh_key, make_node, ubuntu_image, background_instance_service, fake_node_agent, database_session
):
    await add_ssh_key(employee)
    await make_node()
    created = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )
    instance_id = created.json()["id"]

    await background_instance_service.run_create_job(instance_id)

    instance = await database_session.get(Instance, instance_id)
    await database_session.refresh(instance)
    assert instance.status == "running"
    assert str(instance.ip_address) == FAKE_VIRTUAL_MACHINE_IP_ADDRESS
    assert ("mac-studio-1", "POST", "/vms") in fake_node_agent.requests


async def test_create_job_records_why_it_failed(
    client, employee, add_ssh_key, make_node, ubuntu_image, background_instance_service, fake_node_agent, database_session
):
    await add_ssh_key(employee)
    await make_node()
    created = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )
    fake_node_agent.refuse_creating = True

    await background_instance_service.run_create_job(created.json()["id"])

    instance = await database_session.get(Instance, created.json()["id"])
    await database_session.refresh(instance)
    assert instance.status == "failed"
    assert "disk full" in instance.failure_message


async def test_delete_job_removes_the_vm_and_frees_the_space(
    client, employee, add_ssh_key, make_node, ubuntu_image, background_instance_service, fake_node_agent, database_session
):
    await add_ssh_key(employee)
    node = await make_node()
    created = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )
    instance_id = created.json()["id"]
    await background_instance_service.run_create_job(instance_id)
    await client.delete(f"{INSTANCES_URL}/{instance_id}", headers=authorization_headers(employee))

    await background_instance_service.run_delete_job(instance_id)

    instance = await database_session.get(Instance, instance_id)
    await database_session.refresh(instance)
    await database_session.refresh(node)
    assert instance.status == "deleted"
    assert fake_node_agent.virtual_machines == {}
    assert node.allocated_memory_in_gigabytes == 0
    listed = await client.get(INSTANCES_URL, headers=authorization_headers(employee))
    assert listed.json() == []


async def test_stop_and_start_jobs(
    client, employee, make_node, make_instance, background_instance_service, fake_node_agent, database_session
):
    node = await make_node()
    instance = await make_instance(employee, node)
    fake_node_agent.virtual_machines[(node.name, instance.tart_vm_name)] = {
        "name": instance.tart_vm_name, "state": "running", "ip_address": FAKE_VIRTUAL_MACHINE_IP_ADDRESS,
    }

    await client.post(f"{INSTANCES_URL}/{instance.id}/stop", headers=authorization_headers(employee))
    await background_instance_service.run_stop_job(instance.id)
    await database_session.refresh(instance)
    assert instance.status == "stopped"
    assert instance.ip_address is None

    await client.post(f"{INSTANCES_URL}/{instance.id}/start", headers=authorization_headers(employee))
    await background_instance_service.run_start_job(instance.id)
    await database_session.refresh(instance)
    assert instance.status == "running"


# ── Macs: registering and heartbeats ─────────────────────────────────────────


async def test_registered_mac_comes_online_with_its_first_heartbeat(client, admin, database_session):
    registered = await client.post(
        "/api/nodes",
        json={"name": "Mac-Studio-3", "agent_url": "http://192.168.1.23:7070", "public_address": "192.168.1.23"},
        headers=authorization_headers(admin),
    )
    node_id = registered.json()["node"]["id"]
    agent_token = registered.json()["agent_token"]
    assert registered.json()["node"]["name"] == "mac-studio-3"
    assert registered.json()["node"]["status"] == "offline"

    heartbeat = await client.post(
        f"/api/nodes/{node_id}/heartbeat",
        json={"total_cpu_cores": 24, "total_memory_in_gigabytes": 128, "total_disk_in_gigabytes": 1800, "agent_version": "0.1.0"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )

    assert heartbeat.status_code == 200
    assert heartbeat.json()["status"] == "online"
    assert heartbeat.json()["free_memory_in_gigabytes"] == 120


async def test_heartbeat_with_a_wrong_token_is_refused(client, make_node):
    node = await make_node()

    response = await client.post(
        f"/api/nodes/{node.id}/heartbeat",
        json={"total_cpu_cores": 24, "total_memory_in_gigabytes": 128, "total_disk_in_gigabytes": 1800, "agent_version": "0.1.0"},
        headers={"Authorization": "Bearer not-the-token"},
    )

    assert response.status_code == 401


async def test_heartbeat_keeps_a_mac_in_maintenance(client, make_node, database_session):
    node = await make_node(status="maintenance")

    await client.post(
        f"/api/nodes/{node.id}/heartbeat",
        json={"total_cpu_cores": 24, "total_memory_in_gigabytes": 128, "total_disk_in_gigabytes": 1800, "agent_version": "0.1.0"},
        headers={"Authorization": f"Bearer {node.agent_token}"},
    )

    refreshed_node = await database_session.get(Node, node.id)
    await database_session.refresh(refreshed_node)
    assert refreshed_node.status == "maintenance"


# ── Keys for the trinity-jump account on a Mac (sshd asks for them at each login) ─


async def get_jump_keys(client, node, agent_token: str | None = None):
    return await client.get(
        f"{INSTANCES_URL}/ssh-jump-keys?node_id={node.id}",
        headers={"Authorization": f"Bearer {agent_token or node.agent_token}"},
    )


async def test_jump_keys_only_open_the_owners_own_vms(
    client, employee, make_user, add_ssh_key, make_node, make_instance, database_session
):
    node = await make_node()
    await add_ssh_key(employee)
    await make_instance(employee, node)
    colleague_without_instances = await make_user()
    await add_ssh_key(colleague_without_instances)

    response = await get_jump_keys(client, node)

    assert response.status_code == 200
    lines = response.text.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith(
        f'restrict,port-forwarding,permitopen="{FAKE_VIRTUAL_MACHINE_IP_ADDRESS}:22" ssh-ed25519 '
    )


async def test_jump_keys_leave_out_stopped_instances_and_other_macs(
    client, employee, add_ssh_key, make_node, make_instance
):
    this_mac = await make_node("mac-studio-1")
    other_mac = await make_node("mac-studio-2")
    await add_ssh_key(employee)
    await make_instance(employee, this_mac, status="stopped")
    await make_instance(employee, other_mac)

    response = await get_jump_keys(client, this_mac)

    assert response.text == ""


async def test_jump_keys_lock_out_disabled_people(
    client, make_user, add_ssh_key, make_node, make_instance
):
    node = await make_node()
    person_who_left = await make_user(status=UserStatus.DISABLED)
    await add_ssh_key(person_who_left)
    await make_instance(person_who_left, node)

    response = await get_jump_keys(client, node)

    assert response.text == ""


async def test_jump_keys_need_the_macs_own_agent_token(client, make_node):
    node = await make_node("mac-studio-1")
    other_node = await make_node("mac-studio-2")

    response = await get_jump_keys(client, node, agent_token=other_node.agent_token)

    assert response.status_code == 401


# ── Progress while creating ──────────────────────────────────────────────────


@pytest.fixture
def no_waiting_between_checks(monkeypatch):
    monkeypatch.setattr(instance_service_module, "CHECK_INTERVAL_IN_SECONDS", 0)


async def test_creating_progress_is_saved_and_cleared_when_running(
    client, employee, add_ssh_key, make_node, ubuntu_image, background_instance_service, fake_node_agent,
    database_session, no_waiting_between_checks, monkeypatch,
):
    await add_ssh_key(employee)
    await make_node()
    created = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )
    instance_id = created.json()["id"]
    fake_node_agent.reports_while_creating = [
        {"state": "creating", "creation_step": "getting_image", "download_percent": 40},
        {"state": "creating", "creation_step": "waiting_for_network"},
    ]
    saved_progress = []
    save_progress = background_instance_service.instance_repository.save_progress

    async def remember_progress_when_saved():
        instance = await database_session.get(Instance, instance_id)
        saved_progress.append((instance.creation_step, instance.download_percent))
        await save_progress()

    monkeypatch.setattr(background_instance_service.instance_repository, "save_progress", remember_progress_when_saved)

    await background_instance_service.run_create_job(instance_id)

    assert ("getting_image", 40) in saved_progress
    assert ("waiting_for_network", None) in saved_progress
    response = await client.get(f"{INSTANCES_URL}/{instance_id}", headers=authorization_headers(employee))
    assert response.json()["status"] == "running"
    assert response.json()["creation_step"] is None
    assert response.json()["download_percent"] is None


async def test_failed_instance_shows_the_step_it_stopped_at(
    client, employee, add_ssh_key, make_node, ubuntu_image, background_instance_service, fake_node_agent,
    no_waiting_between_checks,
):
    await add_ssh_key(employee)
    await make_node()
    created = await client.post(
        INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee)
    )
    fake_node_agent.reports_while_creating = [
        {"state": "creating", "creation_step": "getting_image", "download_percent": 63},
        {"state": "failed", "error_message": "tart clone failed: no space left on device"},
    ]

    await background_instance_service.run_create_job(created.json()["id"])

    response = await client.get(f"{INSTANCES_URL}/{created.json()['id']}", headers=authorization_headers(employee))
    instance = response.json()
    assert instance["status"] == "failed"
    assert (instance["creation_step"], instance["download_percent"]) == ("getting_image", 63)
    assert "no space left" in instance["failure_message"]


async def test_status_change_restarts_the_timer(
    client, employee, make_node, make_instance, database_session
):
    instance = await make_instance(employee, await make_node())
    instance.status_changed_at = datetime.now(UTC) - timedelta(days=1)
    await database_session.commit()

    response = await client.post(f"{INSTANCES_URL}/{instance.id}/stop", headers=authorization_headers(employee))

    changed_at = datetime.fromisoformat(response.json()["status_changed_at"])
    assert datetime.now(UTC) - changed_at < timedelta(minutes=1)


# ── Macs adding themselves with the join code, and following their address ──


def join_request(join_code: str = TEST_NODE_JOIN_CODE, name: str = "mac-studio-2") -> dict:
    """What setup-mac.sh node sends."""
    return {
        "join_code": join_code,
        "name": name,
        "agent_url": "http://192.168.1.22:7070",
        "public_address": "192.168.1.22",
    }


def heartbeat_from(address: str | None) -> dict:
    return {
        "total_cpu_cores": 24,
        "total_memory_in_gigabytes": 128,
        "total_disk_in_gigabytes": 1800,
        "agent_version": "0.1.0",
        "address": address,
    }


async def test_a_mac_joins_with_the_join_code_and_reports_with_its_token(client, admin):
    joined = await client.post("/api/nodes/join", json=join_request())

    assert joined.status_code == 201
    node_id = joined.json()["node"]["id"]
    heartbeat = await client.post(
        f"/api/nodes/{node_id}/heartbeat",
        json=heartbeat_from("192.168.1.22"),
        headers={"Authorization": f"Bearer {joined.json()['agent_token']}"},
    )
    assert heartbeat.json()["status"] == "online"
    audit = await client.get("/api/audit-logs?target_type=node", headers=authorization_headers(admin))
    assert audit.json()["entries"][0]["action"] == "node.joined"
    assert audit.json()["entries"][0]["actor_user_id"] is None


async def test_a_wrong_join_code_is_refused(client, admin):
    # Read before the refused request: its rollback would expire the admin's row in the test session.
    admin_headers = authorization_headers(admin)

    response = await client.post("/api/nodes/join", json=join_request(join_code="guessed"))

    assert response.status_code == 401
    listed = await client.get("/api/nodes", headers=admin_headers)
    assert listed.json() == []


async def test_a_mac_cannot_join_under_a_name_already_taken(client, make_node):
    await make_node(name="mac-studio-2")

    response = await client.post("/api/nodes/join", json=join_request(name="mac-studio-2"))

    assert response.status_code == 409


async def test_admins_see_the_join_code_from_the_install(client, admin, employee):
    shown = await client.get("/api/nodes/join-code", headers=authorization_headers(admin))
    refused = await client.get("/api/nodes/join-code", headers=authorization_headers(employee))

    assert shown.json()["code"] == TEST_NODE_JOIN_CODE
    assert refused.status_code == 403


async def test_a_new_join_code_stops_the_old_one(client, admin):
    # Read before the refused request: its rollback would expire the admin's row in the test session.
    admin_headers = authorization_headers(admin)
    replaced = await client.post("/api/nodes/join-code", headers=admin_headers)
    new_code = replaced.json()["code"]

    with_old_code = await client.post("/api/nodes/join", json=join_request())
    with_new_code = await client.post("/api/nodes/join", json=join_request(join_code=new_code))

    assert new_code != TEST_NODE_JOIN_CODE
    assert with_old_code.status_code == 401
    assert with_new_code.status_code == 201
    shown = await client.get("/api/nodes/join-code", headers=admin_headers)
    assert shown.json()["code"] == new_code


async def test_a_mac_with_a_new_ip_address_is_followed(client, admin, database_session):
    joined = await client.post("/api/nodes/join", json=join_request())
    node_id = joined.json()["node"]["id"]

    heartbeat = await client.post(
        f"/api/nodes/{node_id}/heartbeat",
        json=heartbeat_from("192.168.1.57"),
        headers={"Authorization": f"Bearer {joined.json()['agent_token']}"},
    )

    assert heartbeat.json()["agent_url"] == "http://192.168.1.57:7070"
    assert heartbeat.json()["public_address"] == "192.168.1.57"
    audit = await client.get("/api/audit-logs?target_type=node", headers=authorization_headers(admin))
    latest_entry = audit.json()["entries"][0]
    assert latest_entry["action"] == "node.address_changed"
    assert latest_entry["details"]["public_address"] == {"from": "192.168.1.22", "to": "192.168.1.57"}


async def test_host_names_and_unusable_addresses_are_kept(client, make_node):
    # make_node uses host names (mac-studio-1.test), which an admin typed in on purpose.
    node = await make_node()

    for address in ["192.168.1.57", "127.0.0.1", "not an address", None]:
        response = await client.post(
            f"/api/nodes/{node.id}/heartbeat",
            json=heartbeat_from(address),
            headers={"Authorization": f"Bearer {node.agent_token}"},
        )
        assert response.status_code == 200
        assert response.json()["agent_url"] == "http://mac-studio-1.test:7070"
        assert response.json()["public_address"] == "mac-studio-1.test"


async def test_a_loopback_address_is_never_followed(client):
    joined = await client.post("/api/nodes/join", json=join_request())

    heartbeat = await client.post(
        f"/api/nodes/{joined.json()['node']['id']}/heartbeat",
        json=heartbeat_from("127.0.0.1"),
        headers={"Authorization": f"Bearer {joined.json()['agent_token']}"},
    )

    assert heartbeat.json()["agent_url"] == "http://192.168.1.22:7070"



async def test_an_address_that_only_works_on_the_mac_itself_is_refused(client, admin, make_node):
    node = await make_node()
    node_id, admin_headers = node.id, authorization_headers(admin)

    for address in ["localhost", "127.0.0.1", "LOCALHOST", "0.0.0.0", "::1"]:
        registered = await client.post(
            "/api/nodes",
            json={"name": "mac-studio-9", "agent_url": "http://192.168.1.9:7070", "public_address": address},
            headers=admin_headers,
        )
        joined = await client.post("/api/nodes/join", json={**join_request(), "public_address": address})
        edited = await client.patch(f"/api/nodes/{node_id}", json={"public_address": address}, headers=admin_headers)
        assert (registered.status_code, joined.status_code, edited.status_code) == (422, 422, 422), address
    assert "only works on the Mac itself" in registered.json()["detail"][0]["msg"]


async def test_a_localhost_address_from_before_is_replaced_by_the_real_one(client, make_node, database_session):
    node = await make_node()
    node.public_address = "localhost"
    await database_session.commit()

    response = await client.post(
        f"/api/nodes/{node.id}/heartbeat",
        json=heartbeat_from("172.26.194.76"),
        headers={"Authorization": f"Bearer {node.agent_token}"},
    )

    assert response.json()["public_address"] == "172.26.194.76"
    # The agent URL was a host name an admin typed in, so it is kept.
    assert response.json()["agent_url"] == "http://mac-studio-1.test:7070"

# ── Removing a Mac ───────────────────────────────────────────────────────────


async def test_an_empty_mac_can_be_removed(client, admin, make_node, database_session):
    node = await make_node()
    node_id = node.id

    response = await client.delete(f"/api/nodes/{node_id}", headers=authorization_headers(admin))

    assert response.status_code == 204
    listed = await client.get("/api/nodes", headers=authorization_headers(admin))
    assert listed.json() == []
    audit = await client.get("/api/audit-logs?target_type=node", headers=authorization_headers(admin))
    assert audit.json()["entries"][0]["action"] == "node.removed"


async def test_a_mac_with_instances_cannot_be_removed(
    client, admin, employee, add_ssh_key, make_node, ubuntu_image
):
    await add_ssh_key(employee)
    node = await make_node()
    await client.post(INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee))

    response = await client.delete(f"/api/nodes/{node.id}", headers=authorization_headers(admin))

    assert response.status_code == 409
    assert "Delete them first" in response.json()["detail"]


async def test_a_silent_mac_is_removed_together_with_its_instances(
    client, admin, employee, add_ssh_key, make_node, make_instance, database_session
):
    await add_ssh_key(employee)
    node = await make_node(status="offline", last_heartbeat_at=datetime.now(UTC) - timedelta(days=2))
    node_id, node_name = node.id, node.name
    running = await make_instance(employee, node, status="running", name="web-server")
    stopped = await make_instance(employee, node, status="stopped", name="database")
    running_id, stopped_id = running.id, stopped.id
    node.allocated_cpu_cores, node.allocated_memory_in_gigabytes, node.allocated_disk_in_gigabytes = 4, 8, 100
    await database_session.commit()
    admin_headers, employee_headers = authorization_headers(admin), authorization_headers(employee)

    response = await client.delete(f"/api/nodes/{node_id}?remove_instances=true", headers=admin_headers)

    assert response.status_code == 204
    assert await database_session.get(Node, node_id) is None
    for instance_id in (running_id, stopped_id):
        instance = await database_session.get(Instance, instance_id)
        await database_session.refresh(instance)
        assert instance.status == "deleted"
        assert instance.deleted_at is not None
        assert node_name in instance.failure_message
    assert (await client.get(INSTANCES_URL, headers=employee_headers)).json() == []
    audit_log = (await client.get("/api/audit-logs", headers=admin_headers)).json()["entries"]
    removed_with_mac = [entry for entry in audit_log if entry["action"] == "instance.removed_with_mac"]
    assert sorted(entry["target_name"] for entry in removed_with_mac) == ["database", "web-server"]


async def test_a_mac_that_still_reports_is_not_removed_with_its_instances(
    client, admin, employee, add_ssh_key, make_node, make_instance, database_session
):
    await add_ssh_key(employee)
    node = await make_node()
    node_id = node.id
    instance = await make_instance(employee, node, status="running")
    instance_id = instance.id

    response = await client.delete(f"/api/nodes/{node_id}?remove_instances=true", headers=authorization_headers(admin))

    assert response.status_code == 409
    assert "still reporting" in response.json()["detail"]
    assert await database_session.get(Node, node_id) is not None
    assert (await database_session.get(Instance, instance_id)).deleted_at is None


async def test_employee_cannot_remove_a_mac_with_its_instances(client, employee, make_node):
    node = await make_node(status="offline", last_heartbeat_at=datetime.now(UTC) - timedelta(days=2))

    response = await client.delete(f"/api/nodes/{node.id}?remove_instances=true", headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_deleted_instances_do_not_block_removing_their_mac(
    client, admin, employee, make_node, make_instance, database_session
):
    node = await make_node()
    deleted_instance = await make_instance(employee, node, status="deleted")
    deleted_instance.deleted_at = datetime.now(UTC)
    await database_session.commit()

    response = await client.delete(f"/api/nodes/{node.id}", headers=authorization_headers(admin))

    assert response.status_code == 204
    await database_session.refresh(deleted_instance)
    assert deleted_instance.node_id is None


async def test_employee_cannot_remove_a_mac(client, employee, make_node):
    node = await make_node()

    response = await client.delete(f"/api/nodes/{node.id}", headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_a_removed_macs_agent_is_refused(client, admin, make_node):
    node = await make_node()
    agent_token = node.agent_token
    node_id = node.id
    await client.delete(f"/api/nodes/{node_id}", headers=authorization_headers(admin))

    response = await client.post(
        f"/api/nodes/{node_id}/heartbeat",
        json={"total_cpu_cores": 24, "total_memory_in_gigabytes": 128, "total_disk_in_gigabytes": 1800, "agent_version": "0.1.0"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )

    assert response.status_code == 401


# ── Sharing ──────────────────────────────────────────────────────────────────


async def public_keys_of(database_session, user) -> list[str]:
    from sqlalchemy import select

    from app.modules.ssh_keys.models import SshKey

    return list(await database_session.scalars(select(SshKey.public_key).where(SshKey.user_id == user.id)))


async def create_running_instance(client, owner, ubuntu_image, background_instance_service) -> str:
    created = await client.post(INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(owner))
    instance_id = created.json()["id"]
    await background_instance_service.run_create_job(instance_id)
    return instance_id


async def test_owner_shares_instance_and_coworker_sees_it(
    client, make_user, add_ssh_key, make_node, ubuntu_image, background_instance_service, queued_jobs
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    await add_ssh_key(owner)
    await add_ssh_key(coworker)
    await make_node()
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    coworker_headers = authorization_headers(coworker)
    queued_jobs.clear()

    response = await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "Coworker@Trinity.test"}, headers=authorization_headers(owner)
    )

    assert response.status_code == 201
    assert response.json()["email"] == "coworker@trinity.test"
    assert queued_jobs == [("instances.update_ssh_keys", instance_id)]
    listed = (await client.get(INSTANCES_URL, headers=coworker_headers)).json()
    assert [instance["id"] for instance in listed] == [instance_id]
    assert listed[0]["is_shared_with_me"] is True
    assert listed[0]["ssh_command"] is not None
    owner_view = (await client.get(INSTANCES_URL, headers=authorization_headers(owner))).json()
    assert owner_view[0]["shared_with_count"] == 1
    assert owner_view[0]["is_shared_with_me"] is False


async def test_sharing_puts_the_coworkers_keys_in_the_running_vm(
    client, make_user, add_ssh_key, make_node, ubuntu_image, background_instance_service, fake_node_agent,
    database_session, queued_jobs,
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    await add_ssh_key(owner)
    await add_ssh_key(coworker)
    node = await make_node()
    node_name = node.name
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    owner_keys, coworker_keys = await public_keys_of(database_session, owner), await public_keys_of(database_session, coworker)
    owner_headers = authorization_headers(owner)
    coworker_id = coworker.id
    vm_key = (node_name, f"trinity-{instance_id}")
    assert fake_node_agent.authorized_keys[vm_key] == owner_keys

    await client.post(f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "coworker@trinity.test"}, headers=owner_headers)
    await background_instance_service.run_update_ssh_keys_job(instance_id)
    assert fake_node_agent.authorized_keys[vm_key] == owner_keys + coworker_keys

    removed = await client.delete(f"{INSTANCES_URL}/{instance_id}/shares/{coworker_id}", headers=owner_headers)
    await background_instance_service.run_update_ssh_keys_job(instance_id)

    assert removed.status_code == 204
    assert fake_node_agent.authorized_keys[vm_key] == owner_keys


async def test_coworker_can_log_in_through_the_jump_account(
    client, make_user, add_ssh_key, make_node, ubuntu_image, background_instance_service, database_session
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    await add_ssh_key(owner)
    await add_ssh_key(coworker)
    node = await make_node()
    node_id, agent_token = node.id, node.agent_token
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    coworker_key = (await public_keys_of(database_session, coworker))[0]
    await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "coworker@trinity.test"}, headers=authorization_headers(owner)
    )

    response = await client.get(
        f"{INSTANCES_URL}/ssh-jump-keys", params={"node_id": str(node_id)}, headers={"Authorization": f"Bearer {agent_token}"}
    )

    assert f'permitopen="{FAKE_VIRTUAL_MACHINE_IP_ADDRESS}:22" {coworker_key}' in response.text


async def test_coworker_cannot_stop_delete_or_reshare(
    client, make_user, add_ssh_key, make_node, ubuntu_image, background_instance_service
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    third_person = await make_user(email="third@trinity.test")
    for person in (owner, coworker, third_person):
        await add_ssh_key(person)
    await make_node()
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    coworker_headers = authorization_headers(coworker)
    await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "coworker@trinity.test"}, headers=authorization_headers(owner)
    )

    stop = await client.post(f"{INSTANCES_URL}/{instance_id}/stop", headers=coworker_headers)
    delete = await client.delete(f"{INSTANCES_URL}/{instance_id}", headers=coworker_headers)
    reshare = await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "third@trinity.test"}, headers=coworker_headers
    )

    assert (stop.status_code, delete.status_code, reshare.status_code) == (404, 404, 404)


async def test_coworker_can_leave_a_shared_instance(
    client, make_user, add_ssh_key, make_node, ubuntu_image, background_instance_service
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    await add_ssh_key(owner)
    await add_ssh_key(coworker)
    await make_node()
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    coworker_id, coworker_headers = coworker.id, authorization_headers(coworker)
    await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "coworker@trinity.test"}, headers=authorization_headers(owner)
    )

    response = await client.delete(f"{INSTANCES_URL}/{instance_id}/shares/{coworker_id}", headers=coworker_headers)

    assert response.status_code == 204
    assert (await client.get(INSTANCES_URL, headers=coworker_headers)).json() == []


async def test_sharing_refuses_unknown_people_and_people_without_keys(
    client, make_user, add_ssh_key, make_node, ubuntu_image, background_instance_service
):
    owner = await make_user()
    await make_user(email="no-key@trinity.test")
    await make_user(email="disabled@trinity.test", status=UserStatus.DISABLED)
    await add_ssh_key(owner)
    await make_node()
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    owner_headers = authorization_headers(owner)
    owner_email = owner.email

    def share_with(email: str):
        return client.post(f"{INSTANCES_URL}/{instance_id}/shares", json={"email": email}, headers=owner_headers)

    assert (await share_with("nobody@trinity.test")).status_code == 404
    assert (await share_with("disabled@trinity.test")).status_code == 404
    assert (await share_with(owner_email)).status_code == 400
    no_key = await share_with("no-key@trinity.test")
    assert no_key.status_code == 409
    assert "no SSH key" in no_key.json()["detail"]


# ── Choosing which SSH keys may log in ───────────────────────────────────────


async def add_key_through_portal(client, user, name: str) -> dict:
    response = await client.post(
        "/api/ssh-keys", json={"name": name, "public_key": make_ed25519_public_key(name)}, headers=authorization_headers(user)
    )
    assert response.status_code == 201
    return response.json()


async def test_only_the_chosen_keys_go_into_the_new_vm(
    client, employee, make_node, ubuntu_image, background_instance_service, fake_node_agent
):
    node = await make_node()
    node_name = node.name
    work_laptop = await add_key_through_portal(client, employee, "work-laptop")
    await add_key_through_portal(client, employee, "home-desktop")

    created = await client.post(
        INSTANCES_URL,
        json={**instance_request(ubuntu_image.id), "ssh_key_ids": [work_laptop["id"]]},
        headers=authorization_headers(employee),
    )
    instance = created.json()
    await background_instance_service.run_create_job(instance["id"])

    assert created.status_code == 202
    assert [ssh_key["name"] for ssh_key in instance["ssh_keys"]] == ["work-laptop"]
    assert fake_node_agent.authorized_keys[(node_name, f"trinity-{instance['id']}")] == [work_laptop["public_key"]]


async def test_without_a_choice_all_my_keys_go_in(client, employee, make_node, ubuntu_image):
    await make_node()
    await add_key_through_portal(client, employee, "work-laptop")
    await add_key_through_portal(client, employee, "home-desktop")

    created = await client.post(INSTANCES_URL, json=instance_request(ubuntu_image.id), headers=authorization_headers(employee))

    assert [ssh_key["name"] for ssh_key in created.json()["ssh_keys"]] == ["work-laptop", "home-desktop"]


async def test_choosing_no_key_or_someone_elses_key_is_refused(client, make_user, make_node, ubuntu_image):
    owner, other_person = await make_user(), await make_user()
    await make_node()
    await add_key_through_portal(client, owner, "work-laptop")
    other_key = await add_key_through_portal(client, other_person, "their-laptop")
    owner_headers = authorization_headers(owner)
    request_body = instance_request(ubuntu_image.id)

    no_key = await client.post(INSTANCES_URL, json={**request_body, "ssh_key_ids": []}, headers=owner_headers)
    their_key = await client.post(
        INSTANCES_URL, json={**request_body, "ssh_key_ids": [other_key["id"]]}, headers=owner_headers
    )

    assert no_key.status_code == 400
    assert their_key.status_code == 400


async def test_changing_the_keys_of_a_running_instance_updates_the_vm(
    client, employee, make_node, ubuntu_image, background_instance_service, fake_node_agent, queued_jobs
):
    node = await make_node()
    node_name = node.name
    work_laptop = await add_key_through_portal(client, employee, "work-laptop")
    home_desktop = await add_key_through_portal(client, employee, "home-desktop")
    instance_id = await create_running_instance(client, employee, ubuntu_image, background_instance_service)
    queued_jobs.clear()

    response = await client.put(
        f"{INSTANCES_URL}/{instance_id}/ssh-keys",
        json={"ssh_key_ids": [home_desktop["id"]]},
        headers=authorization_headers(employee),
    )
    await background_instance_service.run_update_ssh_keys_job(instance_id)

    assert response.status_code == 200
    assert [ssh_key["name"] for ssh_key in response.json()["ssh_keys"]] == ["home-desktop"]
    assert queued_jobs == [("instances.update_ssh_keys", instance_id)]
    assert fake_node_agent.authorized_keys[(node_name, f"trinity-{instance_id}")] == [home_desktop["public_key"]]
    assert work_laptop["public_key"] not in fake_node_agent.authorized_keys[(node_name, f"trinity-{instance_id}")]


async def test_people_it_is_shared_with_cannot_change_the_owners_keys(
    client, make_user, make_node, ubuntu_image, background_instance_service
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    await make_node()
    owner_key = await add_key_through_portal(client, owner, "work-laptop")
    await add_key_through_portal(client, coworker, "their-laptop")
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "coworker@trinity.test"}, headers=authorization_headers(owner)
    )

    response = await client.put(
        f"{INSTANCES_URL}/{instance_id}/ssh-keys",
        json={"ssh_key_ids": [owner_key["id"]]},
        headers=authorization_headers(coworker),
    )

    assert response.status_code == 404


async def test_deleting_a_key_takes_it_out_of_running_vms(
    client, employee, make_node, ubuntu_image, background_instance_service, fake_node_agent, queued_jobs
):
    node = await make_node()
    node_name = node.name
    work_laptop = await add_key_through_portal(client, employee, "work-laptop")
    instance_id = await create_running_instance(client, employee, ubuntu_image, background_instance_service)
    queued_jobs.clear()

    response = await client.delete(f"/api/ssh-keys/{work_laptop['id']}", headers=authorization_headers(employee))
    await background_instance_service.run_update_ssh_keys_job(instance_id)

    assert response.status_code == 204
    assert queued_jobs == [("instances.update_ssh_keys", instance_id)]
    # It was the only key: the VM is left with none, rather than keeping the deleted one.
    assert fake_node_agent.authorized_keys[(node_name, f"trinity-{instance_id}")] == []
    instance = (await client.get(f"{INSTANCES_URL}/{instance_id}", headers=authorization_headers(employee))).json()
    assert instance["ssh_keys"] == []


async def test_deleting_an_unknown_key_changes_no_instance(
    client, make_user, make_node, ubuntu_image, background_instance_service, queued_jobs
):
    owner, other_person = await make_user(), await make_user()
    await make_node()
    owner_key = await add_key_through_portal(client, owner, "work-laptop")
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    owner_headers, other_person_headers = authorization_headers(owner), authorization_headers(other_person)
    queued_jobs.clear()

    response = await client.delete(f"/api/ssh-keys/{owner_key['id']}", headers=other_person_headers)

    assert response.status_code == 404
    assert queued_jobs == []
    instance = (await client.get(f"{INSTANCES_URL}/{instance_id}", headers=owner_headers)).json()
    assert [ssh_key["name"] for ssh_key in instance["ssh_keys"]] == ["work-laptop"]


async def test_jump_keys_only_let_in_the_keys_chosen_for_each_instance(
    client, employee, make_node, ubuntu_image, background_instance_service
):
    node = await make_node()
    work_laptop = await add_key_through_portal(client, employee, "work-laptop")
    home_desktop = await add_key_through_portal(client, employee, "home-desktop")
    created = await client.post(
        INSTANCES_URL,
        json={**instance_request(ubuntu_image.id), "ssh_key_ids": [work_laptop["id"]]},
        headers=authorization_headers(employee),
    )
    await background_instance_service.run_create_job(created.json()["id"])

    response = await get_jump_keys(client, node)

    assert work_laptop["public_key"] in response.text
    assert home_desktop["public_key"] not in response.text


# ── Opening ports in a bridged instance's firewall ───────────────────────────


async def make_bridged_node(make_node, database_session) -> Node:
    node = await make_node()
    node.instance_network = "bridged"
    await database_session.commit()
    return node


def open_ports_url(instance_id) -> str:
    return f"{INSTANCES_URL}/{instance_id}/open-ports"


async def test_owner_opens_a_port_and_the_running_vm_gets_it(
    client, employee, make_node, ubuntu_image, background_instance_service, fake_node_agent, queued_jobs,
    database_session,
):
    node = await make_bridged_node(make_node, database_session)
    node_name = node.name
    await add_key_through_portal(client, employee, "work-laptop")
    instance_id = await create_running_instance(client, employee, ubuntu_image, background_instance_service)
    employee_headers = authorization_headers(employee)
    queued_jobs.clear()

    response = await client.post(open_ports_url(instance_id), json={"port": 8080, "name": " web app "}, headers=employee_headers)
    await background_instance_service.run_update_open_ports_job(instance_id)

    assert response.status_code == 200
    body = response.json()
    assert body["instance_network"] == "bridged"
    assert [(open_port["port"], open_port["name"]) for open_port in body["open_ports"]] == [(8080, "web app")]
    assert queued_jobs == [("instances.update_open_ports", instance_id)]
    assert fake_node_agent.open_ports[(node_name, f"trinity-{instance_id}")] == [8080]

    closed = await client.delete(f"{open_ports_url(instance_id)}/8080", headers=employee_headers)
    await background_instance_service.run_update_open_ports_job(instance_id)

    assert closed.status_code == 200
    assert closed.json()["open_ports"] == []
    assert fake_node_agent.open_ports[(node_name, f"trinity-{instance_id}")] == []


async def test_ports_cannot_be_opened_on_a_private_mac(
    client, employee, make_node, ubuntu_image, background_instance_service
):
    await make_node()
    await add_key_through_portal(client, employee, "work-laptop")
    instance_id = await create_running_instance(client, employee, ubuntu_image, background_instance_service)

    response = await client.post(open_ports_url(instance_id), json={"port": 8080}, headers=authorization_headers(employee))

    assert response.status_code == 409
    assert "private network" in response.json()["detail"]


async def test_ssh_and_a_port_opened_twice_are_refused(
    client, employee, make_node, ubuntu_image, background_instance_service, database_session
):
    await make_bridged_node(make_node, database_session)
    await add_key_through_portal(client, employee, "work-laptop")
    instance_id = await create_running_instance(client, employee, ubuntu_image, background_instance_service)
    employee_headers = authorization_headers(employee)

    ssh = await client.post(open_ports_url(instance_id), json={"port": 22}, headers=employee_headers)
    first = await client.post(open_ports_url(instance_id), json={"port": 3000}, headers=employee_headers)
    second = await client.post(open_ports_url(instance_id), json={"port": 3000}, headers=employee_headers)
    out_of_range = await client.post(open_ports_url(instance_id), json={"port": 70000}, headers=employee_headers)

    assert (ssh.status_code, first.status_code, second.status_code, out_of_range.status_code) == (400, 200, 409, 422)


async def test_people_it_is_shared_with_cannot_open_ports(
    client, make_user, make_node, ubuntu_image, background_instance_service, database_session
):
    owner, coworker = await make_user(), await make_user(email="coworker@trinity.test")
    await make_bridged_node(make_node, database_session)
    await add_key_through_portal(client, owner, "work-laptop")
    await add_key_through_portal(client, coworker, "their-laptop")
    instance_id = await create_running_instance(client, owner, ubuntu_image, background_instance_service)
    coworker_headers = authorization_headers(coworker)
    await client.post(
        f"{INSTANCES_URL}/{instance_id}/shares", json={"email": "coworker@trinity.test"}, headers=authorization_headers(owner)
    )

    response = await client.post(open_ports_url(instance_id), json={"port": 8080}, headers=coworker_headers)

    assert response.status_code == 404


async def test_a_started_instance_gets_its_ports_again(
    client, employee, make_node, ubuntu_image, background_instance_service, fake_node_agent, database_session
):
    node = await make_bridged_node(make_node, database_session)
    node_name = node.name
    await add_key_through_portal(client, employee, "work-laptop")
    instance_id = await create_running_instance(client, employee, ubuntu_image, background_instance_service)
    employee_headers = authorization_headers(employee)
    await client.post(f"{INSTANCES_URL}/{instance_id}/stop", headers=employee_headers)
    await background_instance_service.run_stop_job(instance_id)

    # Opened while stopped: nothing is sent until it starts.
    await client.post(open_ports_url(instance_id), json={"port": 5432, "name": "database"}, headers=employee_headers)
    assert (node_name, f"trinity-{instance_id}") not in fake_node_agent.open_ports
    await client.post(f"{INSTANCES_URL}/{instance_id}/start", headers=employee_headers)
    await background_instance_service.run_start_job(instance_id)

    assert fake_node_agent.open_ports[(node_name, f"trinity-{instance_id}")] == [5432]


# ── Copying database backups between Macs ────────────────────────────────────


def backup_copy_url(node: Node) -> str:
    return f"/api/nodes/{node.id}/backup-copy"


def agent_headers(node: Node) -> dict[str, str]:
    return {"Authorization": f"Bearer {node.agent_token}"}


async def test_mac_one_copies_to_the_macs_that_said_their_user(client, make_node):
    mac_one = await make_node("mac-studio-1")
    mac_two = await make_node("mac-studio-2")
    await make_node("mac-studio-3")  # set up before backup copies: no user yet, so left out
    copying_key = make_ed25519_public_key("trinity-backup-copy-from-mac-studio-1")

    await client.put(backup_copy_url(mac_one), json={"username": "panda", "public_key": copying_key},
                     headers=agent_headers(mac_one))
    await client.put(backup_copy_url(mac_two), json={"username": "studio"}, headers=agent_headers(mac_two))
    plan = await client.get(backup_copy_url(mac_one), headers=agent_headers(mac_one))

    assert plan.status_code == 200
    assert plan.json()["destinations"] == [
        {"name": "mac-studio-2", "address": "mac-studio-2.test", "username": "studio", "is_online": True}
    ]
    assert plan.json()["senders"] == []


async def test_other_macs_learn_the_key_of_mac_one(client, make_node):
    mac_one = await make_node("mac-studio-1")
    mac_two = await make_node("mac-studio-2")
    copying_key = make_ed25519_public_key("trinity-backup-copy-from-mac-studio-1")
    await client.put(backup_copy_url(mac_one), json={"username": "panda", "public_key": copying_key},
                     headers=agent_headers(mac_one))

    plan = await client.put(backup_copy_url(mac_two), json={"username": "studio"}, headers=agent_headers(mac_two))

    assert plan.status_code == 200
    assert plan.json()["senders"] == [{"name": "mac-studio-1", "public_key": copying_key}]
    assert plan.json()["destinations"] == [
        {"name": "mac-studio-1", "address": "mac-studio-1.test", "username": "panda", "is_online": True}
    ]


async def test_a_single_mac_has_nowhere_to_copy_to(client, make_node):
    mac_one = await make_node("mac-studio-1")

    plan = await client.put(
        backup_copy_url(mac_one),
        json={"username": "panda", "public_key": make_ed25519_public_key()},
        headers=agent_headers(mac_one),
    )

    assert plan.json() == {"destinations": [], "senders": []}


async def test_a_silent_mac_is_listed_as_offline(client, make_node):
    mac_one = await make_node("mac-studio-1")
    silent_mac = await make_node("mac-studio-2", last_heartbeat_at=datetime.now(UTC) - timedelta(hours=1))
    await client.put(backup_copy_url(silent_mac), json={"username": "studio"}, headers=agent_headers(silent_mac))

    plan = await client.get(backup_copy_url(mac_one), headers=agent_headers(mac_one))

    assert plan.json()["destinations"][0]["is_online"] is False


async def test_leaving_out_the_key_keeps_it(client, make_node, database_session):
    mac_one = await make_node("mac-studio-1")
    copying_key = make_ed25519_public_key()
    await client.put(backup_copy_url(mac_one), json={"username": "panda", "public_key": copying_key},
                     headers=agent_headers(mac_one))

    # setup-mac.sh node run again on Mac #1 sends only the user.
    await client.put(backup_copy_url(mac_one), json={"username": "panda"}, headers=agent_headers(mac_one))

    await database_session.refresh(mac_one)
    assert mac_one.backup_copy_public_key == copying_key


@pytest.mark.parametrize(
    "settings",
    [
        {"username": "panda; rm -rf /"},
        {"username": ""},
        {"username": "panda", "public_key": "ssh-rsa AAAAB3NzaC1yc2E= someone"},
        {"username": "panda", "public_key": 'ssh-ed25519 AAAA\ncommand="sh" ssh-ed25519 AAAA'},
    ],
)
async def test_odd_settings_are_refused(client, make_node, settings):
    mac_one = await make_node("mac-studio-1")

    response = await client.put(backup_copy_url(mac_one), json=settings, headers=agent_headers(mac_one))

    assert response.status_code == 422


async def test_backup_copies_need_the_macs_own_agent_token(client, make_node):
    mac_one = await make_node("mac-studio-1")
    mac_two = await make_node("mac-studio-2")

    with_other_token = await client.get(backup_copy_url(mac_one), headers=agent_headers(mac_two))
    without_token = await client.put(backup_copy_url(mac_one), json={"username": "panda"})

    assert with_other_token.status_code == 401
    assert without_token.status_code == 401


async def test_setting_up_backup_copies_is_in_the_audit_log(client, admin, make_node):
    mac_one = await make_node("mac-studio-1")
    await client.put(backup_copy_url(mac_one), json={"username": "panda", "public_key": make_ed25519_public_key()},
                     headers=agent_headers(mac_one))

    entries = await client.get("/api/audit-logs", headers=authorization_headers(admin))

    entry = next(entry for entry in entries.json()["entries"] if entry["action"] == "node.backup_copy_set")
    assert entry["target_name"] == "mac-studio-1"
    assert entry["details"]["backup_copy_username"] == {"from": None, "to": "panda"}
