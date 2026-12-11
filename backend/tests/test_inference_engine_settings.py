"""exo on the Macs, controlled from the portal.

- The node-agent asks for exo's secrets with the Mac's agent token: the cluster key and the Hugging Face token.
- An admin switches language models on or off per Mac, and restarts exo; the Mac learns the switch from
  its heartbeat answer and reports how exo is doing in its heartbeats.
"""

from datetime import UTC, datetime, timedelta

from tests.conftest import authorization_headers

SETTINGS_URL = "/api/language-models/inference-engine-settings"


def agent_headers(node) -> dict[str, str]:
    return {"Authorization": f"Bearer {node.agent_token}"}


async def test_a_mac_gets_the_cluster_key_and_every_mac_gets_the_same_one(client, make_node):
    first_mac = await make_node(name="mac-studio-1")
    second_mac = await make_node(name="mac-studio-2")

    first_answer = await client.get(
        SETTINGS_URL, params={"node_id": str(first_mac.id)}, headers=agent_headers(first_mac)
    )
    second_answer = await client.get(
        SETTINGS_URL, params={"node_id": str(second_mac.id)}, headers=agent_headers(second_mac)
    )

    assert first_answer.status_code == 200
    cluster_key = first_answer.json()["cluster_key"]
    assert len(cluster_key) == 64
    assert second_answer.json()["cluster_key"] == cluster_key


async def test_the_hugging_face_token_is_passed_on(client, admin, make_node):
    mac = await make_node()
    await client.patch(
        "/api/system-settings",
        json={"hugging_face_token": "hf_token_used_only_by_the_tests"},
        headers=authorization_headers(admin),
    )

    answer = await client.get(SETTINGS_URL, params={"node_id": str(mac.id)}, headers=agent_headers(mac))

    assert answer.json()["hugging_face_token"] == "hf_token_used_only_by_the_tests"


async def test_a_wrong_agent_token_gets_nothing(client, make_node):
    mac = await make_node()

    answer = await client.get(
        SETTINGS_URL, params={"node_id": str(mac.id)}, headers={"Authorization": "Bearer not-the-agent-token"}
    )

    assert answer.status_code == 401
    assert "cluster_key" not in answer.text


async def test_another_macs_token_gets_nothing(client, make_node):
    mac = await make_node(name="mac-studio-1")
    other_mac = await make_node(name="mac-studio-2")

    answer = await client.get(SETTINGS_URL, params={"node_id": str(mac.id)}, headers=agent_headers(other_mac))

    assert answer.status_code == 401


async def test_a_user_login_gets_nothing_not_even_an_admin(client, admin, make_node):
    mac = await make_node()

    answer = await client.get(SETTINGS_URL, params={"node_id": str(mac.id)}, headers=authorization_headers(admin))

    assert answer.status_code == 401


async def test_the_cluster_key_is_not_in_the_system_settings_people_see(client, admin, make_node):
    mac = await make_node()
    cluster_key = (
        await client.get(SETTINGS_URL, params={"node_id": str(mac.id)}, headers=agent_headers(mac))
    ).json()["cluster_key"]

    system_settings = await client.get("/api/system-settings", headers=authorization_headers(admin))

    assert cluster_key not in system_settings.text
    assert "cluster" not in system_settings.text


async def test_without_a_hugging_face_token_the_mac_gets_an_empty_one(client, make_node):
    mac = await make_node()

    answer = await client.get(SETTINGS_URL, params={"node_id": str(mac.id)}, headers=agent_headers(mac))

    assert answer.json()["hugging_face_token"] == ""


# ── The switch per Mac ───────────────────────────────────────────────────────


def heartbeat(**changes) -> dict:
    return {
        "total_cpu_cores": 30,
        "total_memory_in_gigabytes": 96,
        "total_disk_in_gigabytes": 4000,
        "agent_version": "0.1.0",
        **changes,
    }


async def switch_language_models(client, user, mac, runs_language_models: bool):
    return await client.patch(
        f"/api/nodes/{mac.id}", json={"runs_language_models": runs_language_models}, headers=authorization_headers(user)
    )


async def test_language_models_are_off_on_a_new_mac(client, admin, make_node):
    mac = await make_node()

    node = (await client.get(f"/api/nodes/{mac.id}", headers=authorization_headers(admin))).json()

    assert node["runs_language_models"] is False
    assert node["inference_engine"] == {"state": None, "version": None, "problem": None, "exo_node_id": None}


async def test_an_admin_switches_language_models_on_and_the_mac_learns_it_from_its_heartbeat(
    client, admin, make_node
):
    mac = await make_node()

    switched = await switch_language_models(client, admin, mac, True)
    heartbeat_answer = await client.post(
        f"/api/nodes/{mac.id}/heartbeat", json=heartbeat(), headers=agent_headers(mac)
    )

    assert switched.status_code == 200
    assert switched.json()["runs_language_models"] is True
    assert heartbeat_answer.json()["runs_language_models"] is True


async def test_switching_is_in_the_audit_log(client, admin, make_node):
    mac = await make_node()

    await switch_language_models(client, admin, mac, True)

    entries = (
        await client.get(f"/api/audit-logs?target_id={mac.id}", headers=authorization_headers(admin))
    ).json()["entries"]
    assert entries[0]["action"] == "node.updated"
    assert entries[0]["details"]["runs_language_models"] == {"from": False, "to": True}


async def test_an_employee_cannot_switch_language_models_on(client, employee, make_node):
    mac = await make_node()

    answer = await switch_language_models(client, employee, mac, True)

    assert answer.status_code == 403


async def test_the_mac_reports_how_exo_is_doing(client, admin, make_node):
    mac = await make_node()
    report = {
        "state": "failed",
        "version": "1.0.71",
        "problem": "exo does not answer. See ~/.trinity/logs/exo.log",
        "exo_node_id": "12D3KooWExoIdOfThisMac",
    }

    await client.post(
        f"/api/nodes/{mac.id}/heartbeat", json=heartbeat(inference_engine=report), headers=agent_headers(mac)
    )

    node = (await client.get(f"/api/nodes/{mac.id}", headers=authorization_headers(admin))).json()
    assert node["inference_engine"] == report


async def test_an_unknown_exo_state_or_a_long_problem_does_not_refuse_the_heartbeat(client, admin, make_node):
    mac = await make_node()
    report = {"state": "a state of a newer node-agent", "version": "1.0.71", "problem": "x" * 5000}

    answer = await client.post(
        f"/api/nodes/{mac.id}/heartbeat", json=heartbeat(inference_engine=report), headers=agent_headers(mac)
    )

    assert answer.status_code == 200
    assert answer.json()["inference_engine"]["state"] is None
    assert len(answer.json()["inference_engine"]["problem"]) == 1000


async def test_an_older_node_agent_that_says_nothing_about_exo_keeps_working(client, make_node):
    mac = await make_node()

    answer = await client.post(f"/api/nodes/{mac.id}/heartbeat", json=heartbeat(), headers=agent_headers(mac))

    assert answer.status_code == 200
    assert answer.json()["inference_engine"]["state"] is None


# ── Restarting exo ───────────────────────────────────────────────────────────


async def test_an_admin_restarts_exo_on_a_mac(client, admin, make_node, fake_node_agent):
    mac = await make_node()
    await switch_language_models(client, admin, mac, True)

    answer = await client.post(f"/api/nodes/{mac.id}/inference-engine/restart", headers=authorization_headers(admin))

    assert answer.status_code == 200
    assert (mac.name, "POST", "/inference-engine/restart") in fake_node_agent.requests
    entries = (
        await client.get(f"/api/audit-logs?target_id={mac.id}", headers=authorization_headers(admin))
    ).json()["entries"]
    assert entries[0]["action"] == "node.inference_engine_restarted"


async def test_exo_cannot_be_restarted_on_a_mac_that_does_not_run_language_models(
    client, admin, make_node, fake_node_agent
):
    mac = await make_node()

    answer = await client.post(f"/api/nodes/{mac.id}/inference-engine/restart", headers=authorization_headers(admin))

    assert answer.status_code == 409
    assert "Switch them on first" in answer.json()["detail"]
    assert fake_node_agent.requests == []


async def test_exo_cannot_be_restarted_on_a_mac_that_stopped_reporting(client, admin, make_node):
    mac = await make_node(last_heartbeat_at=datetime.now(UTC) - timedelta(minutes=10))
    await switch_language_models(client, admin, mac, True)

    answer = await client.post(f"/api/nodes/{mac.id}/inference-engine/restart", headers=authorization_headers(admin))

    assert answer.status_code == 409


async def test_an_employee_cannot_restart_exo(client, employee, make_node):
    mac = await make_node()

    answer = await client.post(
        f"/api/nodes/{mac.id}/inference-engine/restart", headers=authorization_headers(employee)
    )

    assert answer.status_code == 403
