"""注销账号：口令校验、唯一管理员守卫、个人数据清理、资产转交、头像与令牌失效。"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.deps import build_database
from app.main import create_app

ADMIN = ("admin", "admin12345")
MEMBER = ("bob", "bob12345!")


def _login(client: TestClient, account: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"account": account, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _create_member(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/members",
        json={
            "username": MEMBER[0],
            "display_name": "鲍勃",
            "password": MEMBER[1],
            "role": "member",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return str(response.json()["user_id"])


def _seed_assets(user_id: str, avatar_dir: Path) -> str:
    """给该成员塞一份「什么都有一点」的个人数据，返回头像文件名。"""
    avatar_name = f"{user_id}-seed.png"
    (avatar_dir / avatar_name).write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)

    now = "2026-12-13T12:00:00+00:00"
    with build_database().connect() as connection:
        connection.execute("UPDATE users SET avatar = ? WHERE user_id = ?", (avatar_name, user_id))
        connection.execute(
            "INSERT INTO tasks(task_id, user_id, query, status, output_mode, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("t-bob", user_id, "鲍勃的任务", "completed", "generate", now),
        )
        connection.execute(
            "INSERT INTO task_runs(run_id, task_id, attempt_no, status, started_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("run-bob", "t-bob", 1, "completed", now),
        )
        connection.execute(
            "INSERT INTO memories(user_id, kind, content, created_at) VALUES (?, ?, ?, ?)",
            (user_id, "preference", "鲍勃的偏好", now),
        )
        connection.execute(
            "INSERT INTO user_preferences(user_id, key, value, updated_at) VALUES (?, ?, ?, ?)",
            (user_id, "theme", "dark", now),
        )
        connection.execute(
            "INSERT INTO api_keys(key_id, user_id, label, key_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("key-bob", user_id, "bob-key", "hash-bob", now),
        )
        connection.execute(
            "INSERT INTO mcp_tokens(token_id, user_id, label, token_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("mcp-bob", user_id, "bob-mcp", "hash-mcp-bob", now),
        )
        connection.execute(
            "INSERT INTO knowledge_bases(kb_id, name, owner_id, kind, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("kb-bob", "鲍勃的私人库", user_id, "personal", now, now),
        )
        connection.execute(
            "INSERT INTO collections(collection_id, name, owner_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("col-bob", "鲍勃的资料集", user_id, now, now),
        )
        connection.execute(
            "INSERT INTO team_groups(group_id, name, created_by, created_at) VALUES (?, ?, ?, ?)",
            ("grp-bob", "鲍勃建的分组", user_id, now),
        )
        connection.execute(
            "INSERT INTO kb_shares"
            "(share_id, kb_id, subject_type, subject_id, requested_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("share-bob", "kb-bob", "user", user_id, user_id, now),
        )
        connection.execute(
            "INSERT INTO team_group_members(group_id, user_id, joined_at) VALUES (?, ?, ?)",
            ("grp-bob", user_id, now),
        )
        connection.execute(
            "INSERT INTO op_proposals(proposal_id, actor_id, status, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("prop-bob", user_id, "pending", now, now),
        )
        connection.commit()
    return avatar_name


def _count(table: str, column: str, value: str) -> int:
    with build_database().connect() as connection:
        row = connection.execute(
            f"SELECT COUNT(*) AS n FROM {table} WHERE {column} = ?", (value,)
        ).fetchone()
    return int(row["n"])


@pytest.fixture()
def avatar_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "avatars"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def test_注销成员会清理个人数据并把资产转给管理员(avatar_dir: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        admin_headers = _login(client, *ADMIN)
        user_id = _create_member(client, admin_headers)
        avatar_name = _seed_assets(user_id, avatar_dir)
        member_headers = _login(client, *MEMBER)

        response = client.request(
            "DELETE",
            "/api/auth/account",
            json={"password": MEMBER[1]},
            headers=member_headers,
        )

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["successor_id"] == "u1testuser"
        assert body["deleted"]["tasks"] == 1
        assert body["deleted"]["memories"] == 1
        assert body["deleted"]["api_keys"] == 1
        assert body["deleted"]["mcp_tokens"] == 1
        assert body["deleted"]["group_members"] == 1
        assert body["deleted"]["shares"] == 1
        assert body["deleted"]["knowledge_bases"] == 1

        # 账号与登录态一起消失
        assert client.get("/api/auth/me", headers=member_headers).status_code == 401
        assert (
            client.post(
                "/api/auth/login", json={"account": MEMBER[0], "password": MEMBER[1]}
            ).status_code
            == 401
        )

        # 个人数据清零
        assert _count("tasks", "user_id", user_id) == 0
        assert _count("task_runs", "task_id", "t-bob") == 0
        assert _count("memories", "user_id", user_id) == 0
        assert _count("user_preferences", "user_id", user_id) == 0
        assert _count("api_keys", "user_id", user_id) == 0
        assert _count("mcp_tokens", "user_id", user_id) == 0
        assert _count("auth_tokens", "user_id", user_id) == 0

        # 资产转交，而不是跟着账号消失
        with build_database().connect() as connection:
            kb = connection.execute(
                "SELECT owner_id FROM knowledge_bases WHERE kb_id = 'kb-bob'"
            ).fetchone()
            collection = connection.execute(
                "SELECT owner_id FROM collections WHERE collection_id = 'col-bob'"
            ).fetchone()
            group = connection.execute(
                "SELECT created_by FROM team_groups WHERE group_id = 'grp-bob'"
            ).fetchone()
        assert kb["owner_id"] == "u1testuser"
        assert collection["owner_id"] == "u1testuser"
        assert group["created_by"] == "u1testuser"

        # 头像文件不能留在磁盘上
        assert not (avatar_dir / avatar_name).exists()


def test_密码不对时拒绝注销(avatar_dir: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        admin_headers = _login(client, *ADMIN)
        user_id = _create_member(client, admin_headers)
        member_headers = _login(client, *MEMBER)

        response = client.request(
            "DELETE",
            "/api/auth/account",
            json={"password": "wrong-password"},
            headers=member_headers,
        )

        assert response.status_code == 400
        assert "密码" in response.json()["detail"]
        assert client.get("/api/auth/me", headers=member_headers).status_code == 200
        assert _count("users", "user_id", user_id) == 1


def test_唯一管理员不能注销自己(avatar_dir: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        admin_headers = _login(client, *ADMIN)

        response = client.request(
            "DELETE",
            "/api/auth/account",
            json={"password": ADMIN[1]},
            headers=admin_headers,
        )

        assert response.status_code == 409
        assert "管理员" in response.json()["detail"]
        assert client.get("/api/auth/me", headers=admin_headers).status_code == 200


def test_有第二个管理员时管理员可以注销自己(avatar_dir: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        admin_headers = _login(client, *ADMIN)
        _create_member(client, admin_headers)
        # 把鲍勃提成管理员，此时 admin 已不是唯一管理员
        bob_id = client.get("/api/members", headers=admin_headers).json()["items"][1]["user_id"]
        assert (
            client.patch(
                f"/api/members/{bob_id}", json={"role": "admin"}, headers=admin_headers
            ).status_code
            == 200
        )

        response = client.request(
            "DELETE",
            "/api/auth/account",
            json={"password": ADMIN[1]},
            headers=admin_headers,
        )

        assert response.status_code == 200, response.text
        assert response.json()["successor_id"] == bob_id
        assert client.get("/api/auth/me", headers=admin_headers).status_code == 401
