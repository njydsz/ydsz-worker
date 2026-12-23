"""User-group admin API + member management."""

from __future__ import annotations


async def test_group_crud_members_and_audience(env):
    c, _srv, auth = env

    created = await c.post(
        "/api/user-groups",
        headers=auth,
        json={"name": "工程组", "description": "后端"},
    )
    assert created.status_code == 201, created.text
    group = created.json()
    gid = group["user_group_id"]
    assert group["name"] == "工程组"
    assert group["member_count"] == 0

    listed = await c.get("/api/user-groups", headers=auth)
    assert listed.status_code == 200
    assert any(item["user_group_id"] == gid for item in listed.json())

    renamed = await c.patch(f"/api/user-groups/{gid}", headers=auth, json={"name": "平台组"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "平台组"

    user = await c.post(
        "/api/users",
        headers=auth,
        json={"username": "group_user", "password": "TestPass12", "role": "user"},
    )
    uid = user.json()["id"]

    members = await c.put(f"/api/user-groups/{gid}/members", headers=auth, json={"user_ids": [uid]})
    assert members.status_code == 200, members.text
    assert members.json()["user_ids"] == [uid]

    audience = await c.get("/api/user-groups/audience", headers=auth)
    assert audience.status_code == 200

    deleted = await c.delete(f"/api/user-groups/{gid}", headers=auth)
    assert deleted.status_code == 204


async def test_non_admin_cannot_manage_groups(env):
    from tests.support.auth import TEST_PASSWORD, create_user

    c, _srv, auth = env
    user_auth = await create_user(c, auth, username="plain_user", password=TEST_PASSWORD)
    listed = await c.get("/api/user-groups", headers=user_auth)
    assert listed.status_code == 200
    denied = await c.post("/api/user-groups", headers=user_auth, json={"name": "越权组"})
    assert denied.status_code == 403
