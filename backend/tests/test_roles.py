"""Admin › Roles: creating roles, the built-in admin and employee roles, and handing out permissions."""

from tests.conftest import authorization_headers

ROLES_URL = "/api/roles"


async def test_admin_creates_a_role(client, admin):
    response = await client.post(
        ROLES_URL,
        json={"name": "Contractor", "instance_lifetime_in_days": 7, "permission_keys": ["instances.create"]},
        headers=authorization_headers(admin),
    )

    assert response.status_code == 201
    role = response.json()
    assert role["name"] == "Contractor"
    assert role["instance_lifetime_in_days"] == 7
    assert role["permission_keys"] == ["instances.create"]
    assert role["is_system_role"] is False


async def test_two_roles_cannot_have_the_same_name(client, admin):
    response = await client.post(ROLES_URL, json={"name": "employee"}, headers=authorization_headers(admin))

    assert response.status_code == 409


async def test_employee_cannot_create_roles(client, employee):
    response = await client.post(ROLES_URL, json={"name": "Sneaky"}, headers=authorization_headers(employee))

    assert response.status_code == 403


async def test_built_in_roles_cannot_be_deleted(client, admin, get_role):
    employee_role = await get_role("employee")

    response = await client.delete(f"{ROLES_URL}/{employee_role.id}", headers=authorization_headers(admin))

    assert response.status_code == 409


async def test_built_in_roles_cannot_be_renamed(client, admin, get_role):
    employee_role = await get_role("employee")

    response = await client.patch(
        f"{ROLES_URL}/{employee_role.id}", json={"name": "staff"}, headers=authorization_headers(admin)
    )

    assert response.status_code == 409


async def test_the_admin_role_permissions_cannot_be_changed(client, admin, get_role):
    admin_role = await get_role("admin")

    response = await client.put(
        f"{ROLES_URL}/{admin_role.id}/permissions", json={"permission_keys": []}, headers=authorization_headers(admin)
    )

    assert response.status_code == 409


async def test_role_lifetime_can_be_set_to_never_expire(client, admin, get_role):
    employee_role = await get_role("employee")

    response = await client.patch(
        f"{ROLES_URL}/{employee_role.id}", json={"instance_lifetime_in_days": None}, headers=authorization_headers(admin)
    )

    assert response.json()["instance_lifetime_in_days"] is None


async def test_a_role_manager_cannot_hand_out_permissions_they_do_not_have(client, admin, make_user):
    role_manager = await make_user()
    await client.put(
        f"/api/users/{role_manager.id}/permission-overrides",
        json={"overrides": [{"permission_key": "roles.manage", "effect": "grant"}]},
        headers=authorization_headers(admin),
    )

    response = await client.post(
        ROLES_URL,
        json={"name": "Mac keepers", "permission_keys": ["nodes.manage"]},
        headers=authorization_headers(role_manager),
    )

    assert response.status_code == 403
    assert "nodes.manage" in response.json()["detail"]


async def test_a_custom_role_can_be_deleted_when_nobody_has_it(client, admin):
    created = await client.post(ROLES_URL, json={"name": "Temporary"}, headers=authorization_headers(admin))

    response = await client.delete(f"{ROLES_URL}/{created.json()['id']}", headers=authorization_headers(admin))

    assert response.status_code == 204
