"""Usage of the language models (own, or everyone's for language_models.manage), and each Mac's memory split."""

from datetime import UTC, datetime, timedelta

from app.modules.inference.models import LanguageModelRequest
from tests.conftest import authorization_headers

USAGE_URL = "/api/inference/usage"


async def record(database_session, user, model: str, prompt: int, completion: int, days_ago: int = 0) -> None:
    database_session.add(
        LanguageModelRequest(
            user_id=user.id,
            hugging_face_repository=model,
            outcome="answered",
            prompt_tokens=prompt,
            completion_tokens=completion,
            duration_in_milliseconds=100,
            created_at=datetime.now(UTC) - timedelta(days=days_ago),
        )
    )
    await database_session.commit()


async def test_people_see_their_own_usage_of_the_last_30_days(client, admin, employee, database_session):
    employee_headers = authorization_headers(employee)
    await record(database_session, employee, "mlx-community/A", 10, 5)
    await record(database_session, employee, "mlx-community/A", 20, 5, days_ago=1)
    await record(database_session, employee, "mlx-community/B", 1, 1, days_ago=2)
    await record(database_session, employee, "mlx-community/A", 999, 999, days_ago=40)
    await record(database_session, admin, "mlx-community/A", 500, 500)

    usage = (await client.get(USAGE_URL, headers=employee_headers)).json()

    assert usage["scope"] == "mine"
    assert usage["totals"] == {"requests": 3, "prompt_tokens": 31, "completion_tokens": 11}
    assert [(row["hugging_face_repository"], row["requests"]) for row in usage["by_model"]] == [
        ("mlx-community/A", 2),
        ("mlx-community/B", 1),
    ]
    assert len(usage["by_day"]) == 3
    assert usage["by_person"] == []


async def test_admins_see_everyones_usage_per_person(client, admin, employee, database_session):
    admin_headers = authorization_headers(admin)
    employee_name = employee.full_name
    await record(database_session, employee, "mlx-community/A", 10, 5)
    await record(database_session, admin, "mlx-community/A", 500, 500)

    usage = (await client.get(USAGE_URL, params={"scope": "everyone"}, headers=admin_headers)).json()

    assert usage["totals"]["requests"] == 2
    assert [row["full_name"] for row in usage["by_person"]] == [admin.full_name, employee_name]


async def test_employees_cannot_see_everyones_usage(client, employee):
    response = await client.get(USAGE_URL, params={"scope": "everyone"}, headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_the_memory_split_of_each_mac(client, employee, make_node):
    await make_node(
        name="mac-studio-1",
        runs_language_models=True,
        allocated_memory_in_gigabytes=20,
        language_model_memory_in_gigabytes=30,
    )

    response = await client.get("/api/inference/memory", headers=authorization_headers(employee))

    assert response.status_code == 200
    assert response.json() == [
        {
            "node_name": "mac-studio-1",
            "is_online": True,
            "runs_language_models": True,
            "total_in_gigabytes": 128,
            "kept_for_macos_in_gigabytes": 8,
            "instances_in_gigabytes": 20,
            "language_models_in_gigabytes": 30,
            "free_in_gigabytes": 70,
        }
    ]
