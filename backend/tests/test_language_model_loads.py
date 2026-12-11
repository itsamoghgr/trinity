"""Loading language models with exo, unloading them, and the memory they hold.

Models and instances take memory from the same Macs, first come, first served; a model that does not fit
anywhere is refused with "busy". Every minute the loads follow exo's state (FakeExo here).
"""

import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.modules.audit_logs.models import AuditLogEntry
from app.modules.inference.models import LanguageModelLoad
from app.modules.language_models.models import LanguageModel, LanguageModelCopy
from app.modules.nodes.models import Node
from tests.conftest import authorization_headers

LOADS_URL = "/api/inference/loads"
REPOSITORY = "mlx-community/Qwen3-4B-4bit"
GIGABYTE = 1024**3


async def add_model(database_session) -> LanguageModel:
    language_model = LanguageModel(
        hugging_face_repository=REPOSITORY,
        revision="4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25",
        weights_size_in_bytes=4 * GIGABYTE,
        estimated_memory_in_gigabytes=7,
        architecture="qwen3",
        is_gated=False,
    )
    database_session.add(language_model)
    await database_session.commit()
    return language_model


async def make_ready_mac(database_session, make_node, language_model, name: str, has_copy: bool = True) -> Node:
    """A Mac with language models on, exo running, and (has_copy) the model on disk. 120 GB free."""
    mac = await make_node(
        name=name, runs_language_models=True, inference_engine_state="running", inference_engine_node_id=f"exo-{name}"
    )
    if has_copy:
        database_session.add(LanguageModelCopy(language_model_id=language_model.id, node_id=mac.id, state="ready"))
        await database_session.commit()
    return mac


async def load(client, user, language_model):
    return await client.post(
        LOADS_URL, json={"language_model_id": str(language_model.id)}, headers=authorization_headers(user)
    )


async def memory_held(database_session, mac) -> int:
    await database_session.refresh(mac)
    return mac.language_model_memory_in_gigabytes


async def last_audit_entry(database_session, action: str) -> AuditLogEntry | None:
    return await database_session.scalar(select(AuditLogEntry).where(AuditLogEntry.action == action))


async def the_load(database_session) -> LanguageModelLoad | None:
    database_session.expire_all()
    return await database_session.scalar(select(LanguageModelLoad))


# ── Loading ──────────────────────────────────────────────────────────────────


async def test_a_model_that_fits_on_one_mac_is_loaded_there(
    client, admin, database_session, make_node, fake_node_agent
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    other_mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-2")

    response = await load(client, admin, language_model)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["state"] == "loading"
    assert body["hugging_face_repository"] == REPOSITORY
    assert len(body["shares"]) == 1
    # 4 GB of weights, plus 10%, plus 2 GB for conversations: 6.4, rounded up to 5 + 2.
    assert body["shares"][0]["memory_in_gigabytes"] == 7
    assert body["loaded_by_full_name"] == admin.full_name
    assert len(fake_node_agent.exo.instances) == 1
    assert await memory_held(database_session, mac) + await memory_held(database_session, other_mac) == 7
    entry = await last_audit_entry(database_session, "language_model.loaded")
    assert entry.target_name == REPOSITORY


async def test_a_model_too_big_for_one_mac_is_split_across_two(
    client, admin, database_session, make_node, fake_node_agent
):
    language_model = await add_model(database_session)
    first_mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    second_mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-2")
    fake_node_agent.exo.weights_in_bytes = 150 * GIGABYTE

    response = await load(client, admin, language_model)

    assert response.status_code == 201, response.text
    # 75 GB each, plus 10% (82.5, rounded up), plus 2.
    assert sorted(share["memory_in_gigabytes"] for share in response.json()["shares"]) == [85, 85]
    assert await memory_held(database_session, first_mac) == 85
    assert await memory_held(database_session, second_mac) == 85


async def test_when_no_mac_has_room_the_answer_is_busy(
    client, admin, database_session, make_node, fake_node_agent
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-2")
    fake_node_agent.exo.weights_in_bytes = 300 * GIGABYTE

    response = await load(client, admin, language_model)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "60"
    assert "Busy" in response.json()["detail"]
    assert "Try again later" in response.json()["detail"]
    assert fake_node_agent.exo.instances == {}
    assert await memory_held(database_session, mac) == 0


async def test_memory_taken_by_instances_is_not_available_to_models(
    client, admin, database_session, make_node, fake_node_agent
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    mac.allocated_memory_in_gigabytes = 116
    await database_session.commit()

    response = await load(client, admin, language_model)

    assert response.status_code == 503
    assert "Busy" in response.json()["detail"]


async def test_only_macs_with_the_model_on_disk_and_exo_running_are_used(
    client, admin, database_session, make_node, fake_node_agent
):
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1", has_copy=False)
    stopped_mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-2")
    stopped_mac.inference_engine_state = "off"
    await database_session.commit()

    response = await load(client, admin, language_model)

    assert response.status_code == 503
    assert "No Mac can run" in response.json()["detail"]


async def test_a_loaded_model_is_not_loaded_twice(client, admin, database_session, make_node):
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)

    response = await load(client, admin, language_model)

    assert response.status_code == 409
    assert "already loaded" in response.json()["detail"]


async def test_employees_see_loads_but_cannot_load(client, admin, employee, database_session, make_node):
    employee_headers = authorization_headers(employee)
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)

    refused = await client.post(
        LOADS_URL, json={"language_model_id": str(language_model.id)}, headers=employee_headers
    )
    listed = await client.get(LOADS_URL, headers=employee_headers)

    assert refused.status_code == 403
    assert listed.status_code == 200
    assert [loaded["hugging_face_repository"] for loaded in listed.json()] == [REPOSITORY]


# ── Unloading ────────────────────────────────────────────────────────────────


async def test_unloading_gives_the_memory_back(
    client, admin, database_session, make_node, fake_node_agent
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    load_id = (await load(client, admin, language_model)).json()["id"]

    response = await client.delete(f"{LOADS_URL}/{load_id}", headers=authorization_headers(admin))

    assert response.status_code == 204
    assert fake_node_agent.exo.instances == {}
    assert await memory_held(database_session, mac) == 0
    assert await the_load(database_session) is None
    entry = await last_audit_entry(database_session, "language_model.unloaded")
    assert entry.details == {"reason": "by_hand"}


async def test_a_loaded_model_cannot_leave_the_library(client, admin, database_session, make_node):
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)

    response = await client.delete(f"/api/language-models/{language_model.id}", headers=authorization_headers(admin))

    assert response.status_code == 409
    assert "Unload it first" in response.json()["detail"]


async def test_a_mac_holding_a_model_cannot_be_removed(client, admin, database_session, make_node):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)

    response = await client.delete(f"/api/nodes/{mac.id}", headers=authorization_headers(admin))

    assert response.status_code == 409
    assert "language models loaded" in response.json()["detail"]


async def test_the_list_of_loads_follows_a_loading_model_with_exo(
    client, admin, database_session, make_node, fake_node_agent, monkeypatch
):
    from app.modules.inference.service import InferenceService

    monkeypatch.setattr(InferenceService, "last_loading_check_at", 0.0)
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    exo_instance_id = next(iter(fake_node_agent.exo.instances))

    loading = (await client.get(LOADS_URL, headers=authorization_headers(admin))).json()
    assert [(row["state"], row["layers_loaded"], row["total_layers"]) for row in loading] == [("loading", 3, 36)]

    fake_node_agent.exo.make_ready(exo_instance_id)
    monkeypatch.setattr(InferenceService, "last_loading_check_at", 0.0)
    ready = (await client.get(LOADS_URL, headers=authorization_headers(admin))).json()

    assert [row["state"] for row in ready] == ["ready"]


async def test_the_list_of_loads_asks_exo_at_most_every_two_seconds(
    client, admin, database_session, make_node, fake_node_agent, monkeypatch
):
    from app.modules.inference.service import InferenceService

    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    fake_node_agent.exo.make_ready(next(iter(fake_node_agent.exo.instances)))
    monkeypatch.setattr(InferenceService, "last_loading_check_at", time.monotonic())

    still_loading = (await client.get(LOADS_URL, headers=authorization_headers(admin))).json()

    assert [row["state"] for row in still_loading] == ["loading"]


# ── Every minute ─────────────────────────────────────────────────────────────


async def test_a_model_becomes_ready_when_exo_says_so(
    client, admin, database_session, make_node, fake_node_agent, background_inference_service
):
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    exo_instance_id = next(iter(fake_node_agent.exo.instances))

    await background_inference_service.run_scheduled_checks()
    loading = await the_load(database_session)
    assert (loading.state, loading.layers_loaded, loading.total_layers) == ("loading", 3, 36)

    fake_node_agent.exo.make_ready(exo_instance_id)
    await background_inference_service.run_scheduled_checks()

    assert (await the_load(database_session)).state == "ready"


async def test_a_model_exo_failed_to_load_is_unloaded(
    client, admin, database_session, make_node, fake_node_agent, background_inference_service
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    fake_node_agent.exo.make_fail(next(iter(fake_node_agent.exo.instances)))

    await background_inference_service.run_scheduled_checks()

    assert await the_load(database_session) is None
    assert fake_node_agent.exo.instances == {}
    assert await memory_held(database_session, mac) == 0
    entry = await last_audit_entry(database_session, "language_model.unloaded")
    assert entry.details == {"reason": "failed"}
    assert entry.actor_user_id is None


async def test_a_model_exo_lost_gives_its_memory_back_after_a_grace_time(
    client, admin, database_session, make_node, fake_node_agent, background_inference_service
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    fake_node_agent.exo.drop(next(iter(fake_node_agent.exo.instances)))

    await background_inference_service.run_scheduled_checks()
    assert await the_load(database_session) is not None

    loaded = await the_load(database_session)
    loaded.loaded_at = datetime.now(UTC) - timedelta(minutes=3)
    await database_session.commit()
    await background_inference_service.run_scheduled_checks()

    assert await the_load(database_session) is None
    assert await memory_held(database_session, mac) == 0


async def test_switching_a_mac_off_unloads_its_models(
    client, admin, database_session, make_node, fake_node_agent, background_inference_service
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    await client.patch(
        f"/api/nodes/{mac.id}", json={"runs_language_models": False}, headers=authorization_headers(admin)
    )

    await background_inference_service.run_scheduled_checks()

    assert await the_load(database_session) is None
    assert await memory_held(database_session, mac) == 0
    entry = await last_audit_entry(database_session, "language_model.unloaded")
    assert entry.details == {"reason": "engine_stopped"}


async def test_a_model_nobody_used_for_the_idle_time_is_unloaded(
    client, admin, database_session, make_node, fake_node_agent, background_inference_service
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    fake_node_agent.exo.make_ready(next(iter(fake_node_agent.exo.instances)))
    await background_inference_service.run_scheduled_checks()

    loaded = await the_load(database_session)
    loaded.last_used_at = datetime.now(UTC) - timedelta(days=3)
    await database_session.commit()
    await background_inference_service.run_scheduled_checks()
    assert await the_load(database_session) is not None

    loaded = await the_load(database_session)
    loaded.last_used_at = datetime.now(UTC) - timedelta(days=5)
    await database_session.commit()
    await background_inference_service.run_scheduled_checks()

    assert await the_load(database_session) is None
    assert await memory_held(database_session, mac) == 0
    entry = await last_audit_entry(database_session, "language_model.unloaded")
    assert entry.details == {"reason": "idle"}


async def test_the_checks_conclude_nothing_when_exo_cannot_be_asked(
    client, admin, database_session, make_node, fake_node_agent, background_inference_service
):
    language_model = await add_model(database_session)
    mac = await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    await load(client, admin, language_model)
    loaded = await the_load(database_session)
    loaded.loaded_at = datetime.now(UTC) - timedelta(minutes=10)
    await database_session.commit()
    fake_node_agent.exo.handle = lambda method, path, json: None  # every exo request: 404

    await background_inference_service.run_scheduled_checks()

    assert await the_load(database_session) is not None
    assert await memory_held(database_session, mac) == 7
