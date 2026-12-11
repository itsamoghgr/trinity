"""The language model gateway (/v1, OpenAI-compatible): who may use it, models loading by themselves on the
first request, answers passed on from exo (FakeExo here), errors in OpenAI's shape, and every request recorded.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.modules.api_keys.models import ApiKey
from app.modules.audit_logs.models import AuditLogEntry
from app.modules.inference import service as inference_service_module
from app.modules.inference.models import LanguageModelLoad, LanguageModelRequest
from app.modules.users.models import User
from tests.conftest import authorization_headers
from tests.test_language_model_loads import REPOSITORY, add_model, make_ready_mac

CHAT_URL = "/v1/chat/completions"
MESSAGES = [{"role": "user", "content": "Say hello"}]


@pytest.fixture(autouse=True)
def no_waiting_between_load_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inference_service_module, "SECONDS_BETWEEN_LOAD_CHECKS", 0)


async def make_api_key_headers(client, user) -> dict[str, str]:
    response = await client.post("/api/api-keys", json={"name": "tests"}, headers=authorization_headers(user))
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['key']}"}


async def chat(client, headers, model: str = REPOSITORY, **changes):
    return await client.post(CHAT_URL, json={"model": model, "messages": MESSAGES, **changes}, headers=headers)


async def recorded_requests(database_session) -> list[LanguageModelRequest]:
    database_session.expire_all()
    return list(await database_session.scalars(select(LanguageModelRequest).order_by(LanguageModelRequest.created_at)))


async def the_load(database_session) -> LanguageModelLoad | None:
    database_session.expire_all()
    return await database_session.scalar(select(LanguageModelLoad))


@pytest.fixture
async def ready_model(database_session, make_node, fake_node_agent):
    """A model on one Mac, with exo making new loads ready at once."""
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    fake_node_agent.exo.new_instances_become = "ready"
    return language_model


# ── Answers ──────────────────────────────────────────────────────────────────


async def test_an_unloaded_model_loads_on_the_first_request_and_answers(
    client, employee, database_session, ready_model, fake_node_agent
):
    employee_id = employee.id
    headers = await make_api_key_headers(client, employee)

    response = await chat(client, headers)

    assert response.status_code == 200, response.text
    assert response.json()["choices"][0]["message"]["content"] == "Hello from exo"
    load = await the_load(database_session)
    assert load.state == "ready"
    assert load.loaded_by_user_id == employee_id
    entry = await database_session.scalar(select(AuditLogEntry).where(AuditLogEntry.action == "language_model.loaded"))
    assert entry.actor_user_id == employee_id
    assert fake_node_agent.exo.chat_requests[0]["messages"] == MESSAGES


async def test_the_request_waits_while_the_model_loads(
    client, employee, database_session, ready_model, fake_node_agent, monkeypatch
):
    headers = await make_api_key_headers(client, employee)
    fake_node_agent.exo.new_instances_become = "loading"
    state_reads = 0
    original_handle = fake_node_agent.exo.handle

    def handle(method, path, json_body):
        nonlocal state_reads
        if method == "GET" and path == "state":
            state_reads += 1
            if state_reads == 3:
                fake_node_agent.exo.make_ready(next(iter(fake_node_agent.exo.instances)))
        return original_handle(method, path, json_body)

    monkeypatch.setattr(fake_node_agent.exo, "handle", handle)

    response = await chat(client, headers)

    assert response.status_code == 200, response.text
    assert state_reads == 3


async def test_a_streamed_answer_is_passed_on_and_its_tokens_recorded(
    client, employee, database_session, ready_model
):
    employee_id = employee.id
    headers = await make_api_key_headers(client, employee)

    response = await chat(client, headers, stream=True)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [line.removeprefix("data: ") for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[-1] == "[DONE]"
    words = "".join(json.loads(event)["choices"][0]["delta"].get("content", "") for event in events[:-1])
    assert words == "Hello from exo "
    [record] = await recorded_requests(database_session)
    api_key = await database_session.scalar(select(ApiKey))
    assert (record.user_id, record.api_key_id, record.hugging_face_repository) == (employee_id, api_key.id, REPOSITORY)
    assert (record.outcome, record.prompt_tokens, record.completion_tokens) == ("answered", 12, 4)


async def test_a_plain_answer_has_its_tokens_recorded_too(client, employee, database_session, ready_model):
    headers = await make_api_key_headers(client, employee)

    await chat(client, headers)

    [record] = await recorded_requests(database_session)
    assert (record.outcome, record.prompt_tokens, record.completion_tokens) == ("answered", 12, 4)


async def test_the_model_name_is_matched_in_any_capitals(client, employee, ready_model, fake_node_agent):
    headers = await make_api_key_headers(client, employee)

    response = await chat(client, headers, model=REPOSITORY.upper())

    assert response.status_code == 200
    assert fake_node_agent.exo.chat_requests[0]["model"] == REPOSITORY


async def test_using_a_model_keeps_it_from_the_idle_unload(client, employee, database_session, ready_model):
    headers = await make_api_key_headers(client, employee)
    await chat(client, headers)
    load = await the_load(database_session)
    load.last_used_at = datetime.now(UTC) - timedelta(days=3)
    await database_session.commit()

    await chat(client, headers)

    assert datetime.now(UTC) - (await the_load(database_session)).last_used_at < timedelta(minutes=1)


async def test_the_portal_login_works_as_well(client, employee, database_session, ready_model):
    response = await chat(client, authorization_headers(employee))

    assert response.status_code == 200
    [record] = await recorded_requests(database_session)
    assert record.api_key_id is None


async def test_models_are_listed_as_openai_does(client, employee, ready_model):
    headers = await make_api_key_headers(client, employee)

    response = await client.get("/v1/models", headers=headers)

    assert response.status_code == 200
    assert response.json()["object"] == "list"
    assert [(model["id"], model["object"], model["owned_by"]) for model in response.json()["data"]] == [
        (REPOSITORY, "model", "mlx-community")
    ]


# ── Refusals, in OpenAI's error shape ────────────────────────────────────────


async def test_without_a_key_the_answer_is_401(client):
    response = await chat(client, {})

    assert response.status_code == 401
    assert response.json()["error"]["type"] == "authentication_error"
    assert "API key" in response.json()["error"]["message"]


async def test_an_unknown_key_is_refused(client):
    response = await chat(client, {"Authorization": "Bearer trinity_not-a-real-key"})

    assert response.status_code == 401
    assert "Unknown API key" in response.json()["error"]["message"]


async def test_an_expired_key_is_refused(client, employee, database_session, ready_model):
    headers = await make_api_key_headers(client, employee)
    api_key = await database_session.scalar(select(ApiKey))
    api_key.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await database_session.commit()

    response = await chat(client, headers)

    assert response.status_code == 401
    assert "expired" in response.json()["error"]["message"]


async def test_a_disabled_persons_key_stops_working(client, employee, database_session, ready_model):
    headers = await make_api_key_headers(client, employee)
    user = await database_session.get(User, employee.id)
    user.status = "disabled"
    await database_session.commit()

    response = await chat(client, headers)

    assert response.status_code == 403
    assert response.json()["error"]["type"] == "permission_error"


async def test_without_language_models_use_the_answer_is_403(client, admin, make_user, ready_model):
    await client.post(
        "/api/roles",
        json={"name": "instance viewer", "permission_keys": ["instances.view_all"]},
        headers=authorization_headers(admin),
    )
    viewer = await make_user(role_name="instance viewer", email="viewer@trinity.test")

    response = await chat(client, authorization_headers(viewer))

    assert response.status_code == 403
    assert "language_models.use" in response.json()["error"]["message"]


async def test_a_model_not_in_the_library_is_404(client, employee):
    headers = await make_api_key_headers(client, employee)

    response = await chat(client, headers, model="someone/not-added")

    assert response.status_code == 404
    assert response.json()["error"]["type"] == "not_found_error"


async def test_a_request_without_a_model_is_400(client, employee):
    headers = await make_api_key_headers(client, employee)

    response = await client.post(CHAT_URL, json={"messages": MESSAGES}, headers=headers)
    not_json = await client.post(CHAT_URL, content=b"hello", headers=headers)

    assert response.status_code == 400
    assert '"model"' in response.json()["error"]["message"]
    assert not_json.status_code == 400


async def test_when_no_mac_has_room_the_answer_is_busy(client, employee, ready_model, fake_node_agent):
    headers = await make_api_key_headers(client, employee)
    fake_node_agent.exo.weights_in_bytes = 300 * 1024**3

    response = await chat(client, headers)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "60"
    assert response.json()["error"]["type"] == "overloaded_error"
    assert "Try again later" in response.json()["error"]["message"]


async def test_a_model_exo_fails_to_load_is_a_503_and_is_unloaded(
    client, employee, database_session, ready_model, fake_node_agent
):
    headers = await make_api_key_headers(client, employee)
    fake_node_agent.exo.new_instances_become = "failing"

    response = await chat(client, headers)

    assert response.status_code == 503
    assert "could not be loaded" in response.json()["error"]["message"]
    assert await the_load(database_session) is None
    assert fake_node_agent.exo.instances == {}


async def test_an_error_from_exo_is_passed_on_and_recorded(
    client, employee, database_session, ready_model, fake_node_agent
):
    headers = await make_api_key_headers(client, employee)
    fake_node_agent.exo.chat_status_code = 500

    response = await chat(client, headers)

    assert response.status_code == 500
    assert response.json()["error"]["message"] == "exo: Something broke in exo"
    [record] = await recorded_requests(database_session)
    assert record.outcome == "failed"
