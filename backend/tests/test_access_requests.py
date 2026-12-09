"""Access requests: the public "Request access" form, and approving or rejecting in Admin › Access requests."""

from tests.conftest import authorization_headers

ACCESS_REQUESTS_URL = "/api/access-requests"


def form(email: str = "new.person@trinity.test") -> dict:
    return {"email": email, "full_name": "New Person", "reason": "Need a build machine."}


async def list_pending(client, reviewer) -> list[dict]:
    response = await client.get(f"{ACCESS_REQUESTS_URL}?status=pending", headers=authorization_headers(reviewer))
    return response.json()


async def test_anyone_can_ask_without_logging_in(client, admin):
    response = await client.post(ACCESS_REQUESTS_URL, json=form())

    assert response.status_code == 204
    pending = await list_pending(client, admin)
    assert [request["email"] for request in pending] == ["new.person@trinity.test"]


async def test_asking_twice_keeps_one_request(client, admin):
    await client.post(ACCESS_REQUESTS_URL, json=form())
    await client.post(ACCESS_REQUESTS_URL, json=form())

    assert len(await list_pending(client, admin)) == 1


async def test_existing_account_gets_the_same_answer_but_nothing_is_stored(client, admin, employee):
    response = await client.post(ACCESS_REQUESTS_URL, json=form(employee.email))

    assert response.status_code == 204
    assert await list_pending(client, admin) == []


async def test_badly_written_email_is_refused(client):
    response = await client.post(ACCESS_REQUESTS_URL, json=form("not-an-email"))

    assert response.status_code == 422


async def test_employee_cannot_see_requests(client, employee):
    response = await client.get(ACCESS_REQUESTS_URL, headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_approving_creates_the_account_with_the_chosen_role(client, admin, get_role):
    await client.post(ACCESS_REQUESTS_URL, json=form())
    access_request = (await list_pending(client, admin))[0]
    employee_role = await get_role("employee")

    response = await client.post(
        f"{ACCESS_REQUESTS_URL}/{access_request['id']}/approve",
        json={"role_id": str(employee_role.id)},
        headers=authorization_headers(admin),
    )

    assert response.status_code == 200
    approval = response.json()
    assert approval["access_request"]["status"] == "approved"
    assert approval["user"]["email"] == "new.person@trinity.test"
    assert approval["user"]["status"] == "invited"
    assert approval["user"]["role_name"] == "employee"
    assert "type=invite" in approval["invite_link"]
    assert await list_pending(client, admin) == []


async def test_a_request_cannot_be_approved_twice(client, admin, get_role):
    await client.post(ACCESS_REQUESTS_URL, json=form())
    access_request = (await list_pending(client, admin))[0]
    employee_role = await get_role("employee")
    approve_url = f"{ACCESS_REQUESTS_URL}/{access_request['id']}/approve"
    await client.post(approve_url, json={"role_id": str(employee_role.id)}, headers=authorization_headers(admin))

    response = await client.post(
        approve_url, json={"role_id": str(employee_role.id)}, headers=authorization_headers(admin)
    )

    assert response.status_code == 409


async def test_rejecting_closes_the_request_without_an_account(client, admin):
    await client.post(ACCESS_REQUESTS_URL, json=form())
    access_request = (await list_pending(client, admin))[0]

    response = await client.post(
        f"{ACCESS_REQUESTS_URL}/{access_request['id']}/reject", headers=authorization_headers(admin)
    )

    assert response.json()["status"] == "rejected"
    assert response.json()["created_user_id"] is None


async def test_reviewer_cannot_approve_into_a_role_with_more_permissions(client, admin, make_user, get_role):
    reviewer = await make_user()
    await client.put(
        f"/api/users/{reviewer.id}/permission-overrides",
        json={"overrides": [{"permission_key": "access_requests.review", "effect": "grant"}]},
        headers=authorization_headers(admin),
    )
    await client.post(ACCESS_REQUESTS_URL, json=form())
    access_request = (await list_pending(client, reviewer))[0]
    admin_role = await get_role("admin")

    response = await client.post(
        f"{ACCESS_REQUESTS_URL}/{access_request['id']}/approve",
        json={"role_id": str(admin_role.id)},
        headers=authorization_headers(reviewer),
    )

    assert response.status_code == 403
