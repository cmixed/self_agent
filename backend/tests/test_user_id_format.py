"""uid 只允许字母与数字：生成规则、旧库规整、升级顺序。

背景：团队版之前的默认用户写成 ``local-user``，早期的 ``new_user_id()`` 也带连字符
（``u-<hex>``）。uid 会出现在接口 URL、日志、头像文件名与运维脚本里，连字符容易被
误读/截断，因此统一成「字母 + 数字」。本文件锁住三件事：

1. 新 id 的形状；
2. bootstrap 不再把 ``DEFAULT_USER_ID`` 的字面量当新用户 id；
3. 旧库改名时所有引用列一起改，且必须在 bootstrap 之后跑。
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from app.auth.service import AuthService
from app.memory.sqlite import USER_ID_REFERENCES, SqliteDatabase, is_legacy_user_id
from app.memory.users import (
    UNATTRIBUTED_USER_ID,
    UserRepository,
    is_valid_user_id,
    new_user_id,
)
from tests.conftest import make_settings

UID = re.compile(r"^[A-Za-z0-9]{8,32}$")
NOW = "2026-01-01T00:00:00+00:00"


def _database(tmp_path: Path) -> SqliteDatabase:
    database = SqliteDatabase(tmp_path / "app.db")
    database.initialize()
    return database


def _seed_user(connection: sqlite3.Connection, user_id: str, *, role: str = "admin") -> None:
    connection.execute(
        "INSERT INTO users(user_id, display_name, created_at, username, role, status) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, "老账号", NOW, None, role, "active"),
    )


def _seed_references(connection: sqlite3.Connection, user_id: str) -> None:
    """在每张引用表里各放一行，验证改名时不会漏列。"""
    connection.execute(
        "INSERT INTO auth_tokens(token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        ("tok", user_id, NOW, NOW),
    )
    connection.execute(
        "INSERT INTO api_keys(key_id, user_id, key_hash, created_at) VALUES (?, ?, ?, ?)",
        ("key", user_id, "hash", NOW),
    )
    connection.execute(
        "INSERT INTO auth_email_codes(user_id, purpose, code_hash, created_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, "password_reset", "code", NOW, NOW),
    )
    connection.execute(
        "INSERT INTO user_preferences(user_id, key, value, updated_at) VALUES (?, ?, ?, ?)",
        (user_id, "style", "严谨", NOW),
    )
    connection.execute(
        "INSERT INTO tasks(task_id, user_id, query, status, created_at) VALUES (?, ?, ?, ?, ?)",
        ("task-1", user_id, "写综述", "completed", NOW),
    )
    connection.execute(
        "INSERT INTO memories(user_id, kind, content, created_at) VALUES (?, ?, ?, ?)",
        (user_id, "preference", "偏好简洁", NOW),
    )
    connection.execute(
        "INSERT INTO knowledge_bases(kb_id, name, owner_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        ("kb-1", "我的库", user_id, NOW, NOW),
    )
    connection.execute(
        "INSERT INTO collections(collection_id, name, owner_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        ("col-1", "我的资料集", user_id, NOW, NOW),
    )
    connection.execute(
        "INSERT INTO team_groups(group_id, name, created_by, created_at) VALUES (?, ?, ?, ?)",
        ("grp-1", "算法组", user_id, NOW),
    )
    connection.execute(
        "INSERT INTO team_group_members(group_id, user_id, added_by, joined_at) "
        "VALUES (?, ?, ?, ?)",
        ("grp-1", user_id, user_id, NOW),
    )
    connection.execute(
        "INSERT INTO kb_shares(share_id, kb_id, subject_type, subject_id, requested_by, "
        "decided_by, created_at) VALUES (?, ?, 'user', ?, ?, ?, ?)",
        ("share-user", "kb-1", user_id, user_id, user_id, NOW),
    )
    connection.execute(
        "INSERT INTO kb_shares(share_id, kb_id, subject_type, subject_id, requested_by, "
        "created_at) VALUES (?, ?, 'team', ?, ?, ?)",
        ("share-team", "kb-1", user_id, user_id, NOW),
    )
    connection.execute(
        "INSERT INTO mcp_tokens(token_id, user_id, token_hash, created_at) VALUES (?, ?, ?, ?)",
        ("mcp-1", user_id, "mcp-hash", NOW),
    )
    connection.execute(
        "INSERT INTO op_proposals(proposal_id, actor_id, status, decided_by, created_at, "
        "expires_at) VALUES (?, ?, 'applied', ?, ?, ?)",
        ("prop-1", user_id, user_id, NOW, NOW),
    )


def _count(
    connection: sqlite3.Connection, table: str, column: str, value: str, condition: str = ""
) -> int:
    extra = f" AND {condition}" if condition else ""
    row = connection.execute(
        f'SELECT COUNT(*) AS n FROM "{table}" WHERE "{column}" = ?{extra}', (value,)
    ).fetchone()
    return int(row["n"])


def test_new_user_id_is_letters_and_digits_only() -> None:
    ids = {new_user_id() for _ in range(200)}
    assert len(ids) == 200, "uid 不应重复"
    for value in ids:
        assert value.startswith("u")
        assert UID.fullmatch(value), value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("u3f9a1c7d2e0b", True),
        ("u1testuser", True),
        ("local-user", False),
        ("u-3f9a1c7d2e", False),
        ("u_3f9a1c7d2e", False),
        ("", False),
        ("u3f9", False),
        ("u" * 40, False),
    ],
)
def test_is_valid_user_id(value: str, expected: bool) -> None:
    assert is_valid_user_id(value) is expected


def test_unattributed_placeholder_is_a_valid_uid() -> None:
    """服务层无身份时落库的占位 id 必须合规，且不会被当成历史遗留改写。"""
    assert is_valid_user_id(UNATTRIBUTED_USER_ID)
    assert not is_legacy_user_id(UNATTRIBUTED_USER_ID)


def test_bootstrap_does_not_reuse_legacy_literal(tmp_path: Path) -> None:
    """新库不再把 DEFAULT_USER_ID 的字面量当 uid。"""
    database = _database(tmp_path)
    service = AuthService(UserRepository(database), make_settings(default_user_id=""))

    admin = service.bootstrap()

    assert admin.is_admin
    assert UID.fullmatch(admin.user_id), admin.user_id


def test_bootstrap_ignores_anchor_with_hyphen(tmp_path: Path) -> None:
    """旧 .env 里残留的 ``local-user`` 不能把连字符带进新库。"""
    database = _database(tmp_path)
    service = AuthService(UserRepository(database), make_settings(default_user_id="local-user"))

    admin = service.bootstrap()

    assert admin.user_id != "local-user"
    assert UID.fullmatch(admin.user_id), admin.user_id


def test_bootstrap_keeps_explicit_valid_anchor(tmp_path: Path) -> None:
    """显式配置且形状合规的锚点仍按原值建号（固定 uid 的部署方式不受影响）。"""
    database = _database(tmp_path)
    service = AuthService(UserRepository(database), make_settings(default_user_id="u1fixed0001"))

    admin = service.bootstrap()

    assert admin.user_id == "u1fixed0001"


def test_normalize_renames_every_reference(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with database.connect() as connection:
        _seed_user(connection, "local-user")
        _seed_references(connection, "local-user")
        connection.commit()

    renamed = database.normalize_user_ids()

    new_id = renamed["local-user"]
    assert UID.fullmatch(new_id), new_id
    assert new_id.startswith("u")
    with database.connect() as connection:
        assert _count(connection, "users", "user_id", "local-user") == 0
        assert _count(connection, "users", "user_id", new_id) == 1
        for table, column, condition in USER_ID_REFERENCES:
            assert _count(connection, table, column, "local-user", condition) == 0, (
                f"{table}.{column} 没跟着改"
            )
        # 非 user 主体的共享不是 uid，必须原样保留
        assert (
            _count(connection, "kb_shares", "subject_id", "local-user", "subject_type <> 'user'")
            == 1
        )
        assert _count(connection, "kb_shares", "subject_id", new_id, "subject_type = 'user'") == 1


def test_normalize_strips_hyphen_from_generated_ids(tmp_path: Path) -> None:
    """``u-<hex>`` 保留原随机段，只去掉连字符——日志与备份仍能对上。"""
    database = _database(tmp_path)
    with database.connect() as connection:
        _seed_user(connection, "u-1327fda8eea3")
        connection.commit()

    renamed = database.normalize_user_ids()

    assert renamed == {"u-1327fda8eea3": "u1327fda8eea3"}


def test_normalize_is_idempotent(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with database.connect() as connection:
        _seed_user(connection, "local-user")
        connection.commit()

    assert database.normalize_user_ids()
    assert database.normalize_user_ids() == {}


def test_normalize_keeps_id_stable_for_same_legacy_value(tmp_path: Path) -> None:
    """派生规则是确定性的：两份备份各自迁移会得到同一个新 id。"""
    first = _database(tmp_path / "a")
    second = _database(tmp_path / "b")
    for database in (first, second):
        with database.connect() as connection:
            _seed_user(connection, "local-user")
            connection.commit()

    assert first.normalize_user_ids() == second.normalize_user_ids()


def test_normalize_ignores_ids_that_are_not_known_legacy(tmp_path: Path) -> None:
    """形状不合规但来路不明的 id 不动——排障用的 ``X-User-Id: bob`` 不能被改名。"""
    database = _database(tmp_path)
    with database.connect() as connection:
        _seed_user(connection, "bob")
        connection.commit()

    assert database.normalize_user_ids() == {}


def test_legacy_upgrade_then_rename_keeps_history(tmp_path: Path) -> None:
    """升级顺序：先 bootstrap 就地升级，再改名——历史数据仍在管理员名下。

    真反过来（先改名）bootstrap 会按 ``local-user`` 找不到那行，另建一个管理员，
    旧任务就留在没人能登录的账号下了。
    """
    database = _database(tmp_path)
    with database.connect() as connection:
        # 团队版之前的默认用户：没有用户名与口令，角色是普通成员
        _seed_user(connection, "local-user", role="member")
        _seed_references(connection, "local-user")
        connection.commit()

    service = AuthService(UserRepository(database), make_settings(default_user_id="local-user"))
    admin = service.bootstrap()
    assert admin.user_id == "local-user"
    assert admin.is_admin

    renamed = database.normalize_user_ids()
    new_id = renamed["local-user"]

    with database.connect() as connection:
        assert _count(connection, "tasks", "user_id", new_id) == 1
        assert _count(connection, "memories", "user_id", new_id) == 1
        assert _count(connection, "users", "user_id", new_id) == 1
        row = connection.execute(
            "SELECT role, username FROM users WHERE user_id = ?", (new_id,)
        ).fetchone()
        assert row["role"] == "admin"
        assert row["username"] == "admin"
