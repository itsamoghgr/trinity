"""Copies of the library's models on the Macs.

Every Mac with language models switched on gets every model. One Mac downloads it from Hugging Face, the
others copy it from a Mac that has it over Thunderbolt; a Mac without Thunderbolt, or whose copy failed,
downloads it itself. Each node-agent asks for its plan and reports, with its agent token.
"""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.modules.language_models.models import LanguageModel, LanguageModelCopy
from tests.conftest import authorization_headers

PLAN_URL = "/api/language-models/copies/plan"
REPORT_URL = "/api/language-models/copies/report"
REPOSITORY = "mlx-community/Qwen3-4B-4bit"
REVISION = "4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25"


def agent_headers(node) -> dict[str, str]:
    return {"Authorization": f"Bearer {node.agent_token}"}


async def add_model(database_session, repository: str = REPOSITORY) -> LanguageModel:
    language_model = LanguageModel(
        hugging_face_repository=repository,
        revision=REVISION,
        weights_size_in_bytes=2 * 1024**3,
        estimated_memory_in_gigabytes=5,
        architecture="qwen3",
        is_gated=False,
    )
    database_session.add(language_model)
    await database_session.commit()
    return language_model


async def make_language_model_mac(make_node, name: str, thunderbolt_address: str | None = None):
    return await make_node(name=name, runs_language_models=True, thunderbolt_address=thunderbolt_address)


async def plan(client, node) -> dict:
    response = await client.get(PLAN_URL, params={"node_id": str(node.id)}, headers=agent_headers(node))
    assert response.status_code == 200, response.text
    return response.json()


async def report(client, node, state: str, repository: str = REPOSITORY, **changes) -> None:
    response = await client.put(
        REPORT_URL,
        params={"node_id": str(node.id)},
        json={"copies": [{"hugging_face_repository": repository, "state": state, **changes}]},
        headers=agent_headers(node),
    )
    assert response.status_code == 204, response.text


async def test_the_first_mac_downloads_and_the_others_wait_for_it(client, database_session, make_node):
    await add_model(database_session)
    first_mac = await make_language_model_mac(make_node, "mac-studio-1", "169.254.10.1")
    second_mac = await make_language_model_mac(make_node, "mac-studio-2", "169.254.10.2")

    second_plan = await plan(client, second_mac)
    first_plan = await plan(client, first_mac)

    assert first_plan["copies"][0]["source"] == "hugging_face"
    assert first_plan["copies"][0]["revision"] == REVISION
    assert second_plan["copies"][0]["source"] == "wait"
    assert first_plan["keep"] == [
        {
            "hugging_face_repository": REPOSITORY,
            "revision": REVISION,
            "source": "wait",
            "copy_url": None,
            "copy_ticket": None,
            "copy_ticket_expires_at": None,
        }
    ]


async def test_once_one_mac_has_it_the_others_copy_over_thunderbolt_with_a_ticket(client, database_session, make_node):
    await add_model(database_session)
    first_mac = await make_language_model_mac(make_node, "mac-studio-1", "169.254.10.1")
    second_mac = await make_language_model_mac(make_node, "mac-studio-2", "169.254.10.2")
    await plan(client, first_mac)
    await report(client, first_mac, "ready", bytes_done=100, bytes_total=100)

    copy = (await plan(client, second_mac))["copies"][0]

    assert copy["source"] == "mac"
    assert copy["copy_url"] == "http://169.254.10.1:7070/language-model-files/mlx-community--Qwen3-4B-4bit"
    expected_ticket = hmac.new(
        first_mac.agent_token.encode(),
        f"copy:mlx-community--Qwen3-4B-4bit:{REVISION}:{copy['copy_ticket_expires_at']}".encode(),
        hashlib.sha256,
    ).hexdigest()
    assert copy["copy_ticket"] == expected_ticket
    assert first_mac.agent_token not in str(copy)


async def test_a_mac_without_thunderbolt_downloads_it_itself(client, database_session, make_node):
    await add_model(database_session)
    first_mac = await make_language_model_mac(make_node, "mac-studio-1", "169.254.10.1")
    second_mac = await make_language_model_mac(make_node, "mac-studio-2", None)
    await plan(client, first_mac)
    await report(client, first_mac, "ready")

    assert (await plan(client, second_mac))["copies"][0]["source"] == "hugging_face"


async def test_a_failed_thunderbolt_copy_is_downloaded_instead(client, database_session, make_node):
    await add_model(database_session)
    first_mac = await make_language_model_mac(make_node, "mac-studio-1", "169.254.10.1")
    second_mac = await make_language_model_mac(make_node, "mac-studio-2", "169.254.10.2")
    await plan(client, first_mac)
    await report(client, first_mac, "ready")
    assert (await plan(client, second_mac))["copies"][0]["source"] == "mac"

    await report(client, second_mac, "failed", problem="No route to 169.254.10.1")

    assert (await plan(client, second_mac))["copies"][0]["source"] == "hugging_face"


async def test_a_download_that_went_silent_is_not_waited_for(client, database_session, make_node):
    language_model = await add_model(database_session)
    first_mac = await make_language_model_mac(make_node, "mac-studio-1", "169.254.10.1")
    second_mac = await make_language_model_mac(make_node, "mac-studio-2", "169.254.10.2")
    await plan(client, first_mac)
    await report(client, first_mac, "downloading", bytes_done=10, bytes_total=100)
    assert (await plan(client, second_mac))["copies"][0]["source"] == "wait"

    first_copy = await database_session.scalar(
        select(LanguageModelCopy).where(
            LanguageModelCopy.language_model_id == language_model.id, LanguageModelCopy.node_id == first_mac.id
        )
    )
    first_copy.updated_at = datetime.now(UTC) - timedelta(minutes=10)
    await database_session.commit()
    first_mac.status = "offline"
    await database_session.commit()

    assert (await plan(client, second_mac))["copies"][0]["source"] == "hugging_face"


async def test_a_mac_with_language_models_off_gets_no_copies_but_keeps_its_files(client, database_session, make_node):
    await add_model(database_session)
    mac = await make_node(name="mac-studio-1", runs_language_models=False)

    answer = await plan(client, mac)

    assert answer["copies"] == []
    assert [kept["hugging_face_repository"] for kept in answer["keep"]] == [REPOSITORY]


async def test_progress_shows_on_the_models_page(client, admin, database_session, make_node):
    await add_model(database_session)
    mac = await make_language_model_mac(make_node, "mac-studio-1", "169.254.10.1")
    await plan(client, mac)

    await report(client, mac, "downloading", bytes_done=512, bytes_total=2048, problem=None)

    models = (await client.get("/api/language-models", headers=authorization_headers(admin))).json()
    assert len(models[0]["copies"]) == 1
    copy = models[0]["copies"][0]
    assert copy["node_name"] == "mac-studio-1"
    assert copy["state"] == "downloading"
    assert copy["source"] == "hugging_face"
    assert (copy["bytes_done"], copy["bytes_total"]) == (512, 2048)


async def test_a_long_problem_is_cut_short_not_refused(client, admin, database_session, make_node):
    await add_model(database_session)
    mac = await make_language_model_mac(make_node, "mac-studio-1")

    await report(client, mac, "failed", problem="x" * 5000)

    models = (await client.get("/api/language-models", headers=authorization_headers(admin))).json()
    assert len(models[0]["copies"][0]["problem"]) == 1000


async def test_reports_for_models_not_in_the_library_are_ignored(client, database_session, make_node):
    mac = await make_language_model_mac(make_node, "mac-studio-1")

    await report(client, mac, "ready", repository="someone/removed-model")

    assert list(await database_session.scalars(select(LanguageModelCopy))) == []


async def test_plans_and_reports_need_the_macs_own_agent_token(client, admin, database_session, make_node):
    await add_model(database_session)
    mac = await make_language_model_mac(make_node, "mac-studio-1")
    other_mac = await make_language_model_mac(make_node, "mac-studio-2")

    wrong_token = await client.get(PLAN_URL, params={"node_id": str(mac.id)}, headers=agent_headers(other_mac))
    user_login = await client.get(PLAN_URL, params={"node_id": str(mac.id)}, headers=authorization_headers(admin))
    wrong_report = await client.put(
        REPORT_URL,
        params={"node_id": str(mac.id)},
        json={"copies": [{"hugging_face_repository": REPOSITORY, "state": "ready"}]},
        headers=agent_headers(other_mac),
    )

    assert (wrong_token.status_code, user_login.status_code, wrong_report.status_code) == (401, 401, 401)


async def test_the_thunderbolt_address_comes_from_the_heartbeat(client, admin, make_node):
    mac = await make_node(name="mac-studio-1")
    heartbeat = {
        "total_cpu_cores": 24,
        "total_memory_in_gigabytes": 128,
        "total_disk_in_gigabytes": 1000,
        "agent_version": "0.1.0",
        "thunderbolt_address": "169.254.10.1",
    }

    response = await client.post(f"/api/nodes/{mac.id}/heartbeat", json=heartbeat, headers=agent_headers(mac))
    assert response.status_code == 200, response.text
    node = (await client.get(f"/api/nodes/{mac.id}", headers=authorization_headers(admin))).json()
    assert node["thunderbolt_address"] == "169.254.10.1"

    heartbeat["thunderbolt_address"] = "not an address"
    await client.post(f"/api/nodes/{mac.id}/heartbeat", json=heartbeat, headers=agent_headers(mac))
    node = (await client.get(f"/api/nodes/{mac.id}", headers=authorization_headers(admin))).json()
    assert node["thunderbolt_address"] is None
