"""setup-mac.sh asks for exo's secrets with the Mac's agent token: the cluster key and the Hugging Face token."""

from app.core.configuration import get_settings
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


async def test_the_hugging_face_token_is_passed_on(client, make_node, monkeypatch):
    mac = await make_node()
    monkeypatch.setattr(get_settings(), "hugging_face_token", "hf_token_used_only_by_the_tests")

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
