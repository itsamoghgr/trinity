"""Chats in the portal: only their owner can open them; a message is answered by the model through the gateway,
streamed back, and saved with the answer."""

import json

import pytest
from sqlalchemy import select

from app.modules.conversations.service import title_from
from app.modules.inference import service as inference_service_module
from app.modules.inference.models import LanguageModelRequest
from tests.conftest import authorization_headers
from tests.test_language_model_loads import REPOSITORY, add_model, make_ready_mac

CONVERSATIONS_URL = "/api/conversations"


@pytest.fixture(autouse=True)
def no_waiting_between_load_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inference_service_module, "SECONDS_BETWEEN_LOAD_CHECKS", 0)


@pytest.fixture
async def ready_model(database_session, make_node, fake_node_agent):
    language_model = await add_model(database_session)
    await make_ready_mac(database_session, make_node, language_model, "mac-studio-1")
    fake_node_agent.exo.new_instances_become = "ready"
    return language_model


async def start_chat(client, headers, language_model) -> dict:
    response = await client.post(
        CONVERSATIONS_URL, json={"language_model_id": str(language_model.id)}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def send(client, headers, conversation_id, content: str = "Say hello"):
    return await client.post(
        f"{CONVERSATIONS_URL}/{conversation_id}/messages", json={"content": content}, headers=headers
    )


async def test_a_message_is_answered_streamed_and_saved(client, employee, ready_model, fake_node_agent):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)

    response = await send(client, headers, conversation["id"])

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "data: [DONE]" in response.text
    saved = (await client.get(f"{CONVERSATIONS_URL}/{conversation['id']}", headers=headers)).json()
    assert [(message["role"], message["content"], message["is_complete"]) for message in saved["messages"]] == [
        ("user", "Say hello", True),
        ("assistant", "Hello from exo", True),
    ]
    assert saved["title"] == "Say hello"
    assert fake_node_agent.exo.chat_requests[0]["stream"] is True


async def test_the_whole_conversation_is_sent_each_time(client, employee, ready_model, fake_node_agent):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)
    await send(client, headers, conversation["id"], "First")

    await send(client, headers, conversation["id"], "Second")

    assert fake_node_agent.exo.chat_requests[1]["messages"] == [
        {"role": "user", "content": "First"},
        {"role": "assistant", "content": "Hello from exo"},
        {"role": "user", "content": "Second"},
    ]


async def test_a_message_sent_again_after_a_failure_is_not_doubled(
    client, employee, ready_model, fake_node_agent
):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)
    fake_node_agent.exo.weights_in_bytes = 300 * 1024**3

    busy = await send(client, headers, conversation["id"])
    fake_node_agent.exo.weights_in_bytes = 4 * 1024**3
    answered = await send(client, headers, conversation["id"])

    assert busy.status_code == 503
    assert answered.status_code == 200
    saved = (await client.get(f"{CONVERSATIONS_URL}/{conversation['id']}", headers=headers)).json()
    assert [message["role"] for message in saved["messages"]] == ["user", "assistant"]


async def test_chats_count_as_usage(client, employee, database_session, ready_model):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)

    await send(client, headers, conversation["id"])

    record = await database_session.scalar(select(LanguageModelRequest))
    assert (record.api_key_id, record.prompt_tokens, record.outcome) == (None, 12, "answered")


async def test_nobody_else_can_open_a_chat_not_even_an_admin(client, admin, employee, ready_model):
    conversation = await start_chat(client, authorization_headers(employee), ready_model)
    admin_headers = authorization_headers(admin)

    opened = await client.get(f"{CONVERSATIONS_URL}/{conversation['id']}", headers=admin_headers)
    sent = await send(client, admin_headers, conversation["id"])
    deleted = await client.delete(f"{CONVERSATIONS_URL}/{conversation['id']}", headers=admin_headers)
    listed = (await client.get(CONVERSATIONS_URL, headers=admin_headers)).json()

    assert (opened.status_code, sent.status_code, deleted.status_code) == (404, 404, 404)
    assert listed == []


async def test_a_chat_is_renamed_and_deleted(client, employee, ready_model):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)

    renamed = await client.patch(
        f"{CONVERSATIONS_URL}/{conversation['id']}", json={"title": "Release notes"}, headers=headers
    )
    deleted = await client.delete(f"{CONVERSATIONS_URL}/{conversation['id']}", headers=headers)

    assert renamed.json()["title"] == "Release notes"
    assert deleted.status_code == 204
    assert (await client.get(CONVERSATIONS_URL, headers=headers)).json() == []


async def test_latest_chats_come_first(client, employee, ready_model):
    headers = authorization_headers(employee)
    older = await start_chat(client, headers, ready_model)
    await start_chat(client, headers, ready_model)

    await send(client, headers, older["id"], "Back to this one")

    listed = (await client.get(CONVERSATIONS_URL, headers=headers)).json()
    assert [conversation["id"] for conversation in listed][0] == older["id"]


async def test_a_chat_whose_model_left_the_library_asks_for_another(client, admin, employee, ready_model):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)
    await client.delete(f"/api/language-models/{ready_model.id}", headers=authorization_headers(admin))

    response = await send(client, headers, conversation["id"])

    assert response.status_code == 409
    assert "Choose another model" in response.json()["detail"]


async def test_an_empty_message_is_refused(client, employee, ready_model):
    headers = authorization_headers(employee)
    conversation = await start_chat(client, headers, ready_model)

    response = await send(client, headers, conversation["id"], "   ")

    assert response.status_code == 422


def test_titles_come_from_the_first_line_cut_at_a_word():
    assert title_from("Short question\nwith more lines") == "Short question"
    long_title = title_from("Explain " + "very " * 20 + "slowly")
    assert long_title.endswith("…")
    assert len(long_title) <= 61
    assert " very…" in long_title or long_title.endswith("very…")


def test_the_answer_reader_gathers_text_across_odd_cuts():
    from app.modules.conversations.service import AnswerReader

    events = b"".join(
        b"data: " + json.dumps({"choices": [{"delta": {"content": piece}}]}).encode() + b"\n\n"
        for piece in ["Hel", "lo"]
    )
    reader = AnswerReader()
    for index in range(0, len(events), 7):
        reader.feed(events[index : index + 7])

    assert reader.text() == "Hello"
    assert reader.is_finished is False
