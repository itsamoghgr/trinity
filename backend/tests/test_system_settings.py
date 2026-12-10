"""Settings › System: settings for all of Trinity: when idle language models unload, and the Hugging Face token."""

from tests.conftest import authorization_headers

SYSTEM_SETTINGS_URL = "/api/system-settings"
FOUR_DAYS_IN_MINUTES = 4 * 24 * 60


async def test_models_are_unloaded_after_four_days_to_start_with(client, employee):
    response = await client.get(SYSTEM_SETTINGS_URL, headers=authorization_headers(employee))

    assert response.status_code == 200
    assert response.json()["language_model_idle_unload_minutes"] == FOUR_DAYS_IN_MINUTES


async def test_the_settings_need_a_login(client):
    response = await client.get(SYSTEM_SETTINGS_URL)

    assert response.status_code == 401


async def test_admin_changes_the_idle_unload_time(client, admin):
    response = await client.patch(
        SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": 90}, headers=authorization_headers(admin)
    )

    assert response.status_code == 200
    assert response.json()["language_model_idle_unload_minutes"] == 90
    settings_now = await client.get(SYSTEM_SETTINGS_URL, headers=authorization_headers(admin))
    assert settings_now.json()["language_model_idle_unload_minutes"] == 90


async def test_null_means_models_are_never_unloaded(client, admin):
    response = await client.patch(
        SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": None}, headers=authorization_headers(admin)
    )

    assert response.status_code == 200
    assert response.json()["language_model_idle_unload_minutes"] is None


async def test_sending_nothing_changes_nothing(client, admin):
    response = await client.patch(SYSTEM_SETTINGS_URL, json={}, headers=authorization_headers(admin))

    assert response.json()["language_model_idle_unload_minutes"] == FOUR_DAYS_IN_MINUTES


async def test_the_idle_unload_time_must_be_positive_and_at_most_a_year(client, admin):
    # Made once: a refused request rolls back the shared test session, which expires the admin object.
    admin_headers = authorization_headers(admin)
    for minutes in [0, -5, 365 * 24 * 60 + 1]:
        response = await client.patch(
            SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": minutes}, headers=admin_headers
        )

        assert response.status_code == 422, minutes


async def test_employee_cannot_change_the_idle_unload_time(client, employee):
    response = await client.patch(
        SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": 30}, headers=authorization_headers(employee)
    )

    assert response.status_code == 403
    assert "language_models.manage" in response.json()["detail"]


async def test_a_role_with_language_models_manage_can_change_it(client, admin, make_user):
    role = (
        await client.post(
            "/api/roles",
            json={"name": "model keeper", "permission_keys": ["language_models.manage"]},
            headers=authorization_headers(admin),
        )
    ).json()
    model_keeper = await make_user(role_name=role["name"], email="model-keeper@trinity.test")

    response = await client.patch(
        SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": 60}, headers=authorization_headers(model_keeper)
    )

    assert response.status_code == 200


async def test_changes_are_in_the_audit_log_with_old_and_new_value(client, admin):
    await client.patch(
        SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": 120}, headers=authorization_headers(admin)
    )
    # The same value again is not a change and is not recorded.
    await client.patch(
        SYSTEM_SETTINGS_URL, json={"language_model_idle_unload_minutes": 120}, headers=authorization_headers(admin)
    )

    response = await client.get("/api/audit-logs?target_type=system_settings", headers=authorization_headers(admin))

    entries = response.json()["entries"]
    assert [entry["action"] for entry in entries] == ["system_settings.changed"]
    assert entries[0]["actor_email"] == admin.email
    assert entries[0]["details"] == {
        "language_model_idle_unload_minutes": {"old": FOUR_DAYS_IN_MINUTES, "new": 120}
    }


async def test_employees_may_use_language_models_but_not_add_or_manage_them(client, employee):
    response = await client.get("/api/users/me", headers=authorization_headers(employee))

    permission_keys = response.json()["permission_keys"]
    assert "language_models.use" in permission_keys
    assert "language_models.add" not in permission_keys
    assert "language_models.manage" not in permission_keys


async def test_admins_have_every_language_model_permission(client, admin):
    response = await client.get("/api/users/me", headers=authorization_headers(admin))

    permission_keys = response.json()["permission_keys"]
    for permission_key in ["language_models.use", "language_models.add", "language_models.manage"]:
        assert permission_key in permission_keys


# ── The Hugging Face token ───────────────────────────────────────────────────

HUGGING_FACE_TOKEN = "hf_token_used_only_by_the_tests"


async def set_hugging_face_token(client, user, token: str | None):
    return await client.patch(
        SYSTEM_SETTINGS_URL, json={"hugging_face_token": token}, headers=authorization_headers(user)
    )


async def test_there_is_no_hugging_face_token_to_start_with(client, admin):
    response = await client.get(SYSTEM_SETTINGS_URL, headers=authorization_headers(admin))

    assert response.json()["has_hugging_face_token"] is False


async def test_the_hugging_face_token_is_saved_but_never_shown(client, admin):
    response = await set_hugging_face_token(client, admin, f"  {HUGGING_FACE_TOKEN}  ")

    assert response.status_code == 200
    assert response.json()["has_hugging_face_token"] is True
    assert HUGGING_FACE_TOKEN not in response.text
    settings_now = await client.get(SYSTEM_SETTINGS_URL, headers=authorization_headers(admin))
    assert HUGGING_FACE_TOKEN not in settings_now.text


async def test_null_removes_the_hugging_face_token(client, admin):
    await set_hugging_face_token(client, admin, HUGGING_FACE_TOKEN)

    response = await set_hugging_face_token(client, admin, None)

    assert response.json()["has_hugging_face_token"] is False


async def test_a_hugging_face_token_with_spaces_inside_is_refused(client, admin):
    response = await set_hugging_face_token(client, admin, "hf_one two")

    assert response.status_code == 422


async def test_employee_cannot_set_the_hugging_face_token(client, employee):
    response = await set_hugging_face_token(client, employee, HUGGING_FACE_TOKEN)

    assert response.status_code == 403


async def test_the_audit_log_says_the_token_changed_but_not_what_it_is(client, admin):
    headers = authorization_headers(admin)
    await set_hugging_face_token(client, admin, HUGGING_FACE_TOKEN)
    await set_hugging_face_token(client, admin, HUGGING_FACE_TOKEN + "_new")
    await set_hugging_face_token(client, admin, None)

    response = await client.get("/api/audit-logs?target_type=system_settings", headers=headers)

    assert HUGGING_FACE_TOKEN not in response.text
    details = [entry["details"]["hugging_face_token"] for entry in response.json()["entries"]]
    assert details == [
        {"old": "set", "new": "removed"},
        {"old": "set", "new": "replaced"},
        {"old": "not set", "new": "set"},
    ]


async def test_hugging_face_is_asked_with_the_saved_token(client, admin, fake_hugging_face):
    fake_hugging_face.add_model()
    await set_hugging_face_token(client, admin, HUGGING_FACE_TOKEN)

    await client.post(
        "/api/language-models/check",
        json={"hugging_face_repository": "mlx-community/Qwen3-4B-4bit"},
        headers=authorization_headers(admin),
    )

    assert fake_hugging_face.tokens_sent and set(fake_hugging_face.tokens_sent) == {HUGGING_FACE_TOKEN}
