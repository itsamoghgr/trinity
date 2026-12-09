"""Logging in: which login tokens the backend accepts, and the two-factor (2FA) rule.

Someone who set up an authenticator app must have passed the 2FA step (token says aal2),
or a stolen password alone would be enough to use the API.
"""

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.modules.users.models import User, UserStatus
from tests.conftest import TEST_JWT_SECRET, authorization_headers

MY_PROFILE_URL = "/api/users/me"


async def test_no_login_token_is_refused(client):
    response = await client.get(MY_PROFILE_URL)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_token_signed_with_another_secret_is_refused(client, employee):
    forged_token = jwt.encode(
        {"sub": str(employee.id), "aud": "authenticated", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "not-the-real-secret-not-the-real-secret",
        algorithm="HS256",
    )

    response = await client.get(MY_PROFILE_URL, headers={"Authorization": f"Bearer {forged_token}"})

    assert response.status_code == 401


async def test_expired_token_is_refused(client, employee):
    expired_token = jwt.encode(
        {"sub": str(employee.id), "aud": "authenticated", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    response = await client.get(MY_PROFILE_URL, headers={"Authorization": f"Bearer {expired_token}"})

    assert response.status_code == 401
    assert "expired" in response.json()["detail"]


async def test_login_without_trinity_account_is_refused(client):
    # A Supabase Auth account that has no Trinity user: never saved in the database.
    someone = User(id=uuid.uuid4(), email="stranger@trinity.test")

    response = await client.get(MY_PROFILE_URL, headers=authorization_headers(someone))

    assert response.status_code == 403


async def test_password_alone_is_enough_without_2fa_set_up(client, employee):
    response = await client.get(MY_PROFILE_URL, headers=authorization_headers(employee, "aal1"))

    assert response.status_code == 200
    assert response.json()["email"] == employee.email


async def test_password_alone_is_refused_once_2fa_is_set_up(client, employee, fake_auth_repository):
    fake_auth_repository.user_ids_with_second_factor.add(employee.id)

    response = await client.get(MY_PROFILE_URL, headers=authorization_headers(employee, "aal1"))

    assert response.status_code == 401
    assert "two-factor" in response.json()["detail"]


async def test_password_and_2fa_code_are_accepted(client, employee, fake_auth_repository):
    fake_auth_repository.user_ids_with_second_factor.add(employee.id)

    response = await client.get(MY_PROFILE_URL, headers=authorization_headers(employee, "aal2"))

    assert response.status_code == 200


async def test_disabled_person_is_refused(client, make_user):
    disabled_person = await make_user(status=UserStatus.DISABLED)

    response = await client.get(MY_PROFILE_URL, headers=authorization_headers(disabled_person))

    assert response.status_code == 403
    assert "disabled" in response.json()["detail"]


async def test_first_request_after_setting_a_password_activates_the_account(client, make_user):
    invited_person = await make_user(status=UserStatus.INVITED)

    response = await client.get(MY_PROFILE_URL, headers=authorization_headers(invited_person))

    assert response.status_code == 200
    assert response.json()["status"] == "active"
