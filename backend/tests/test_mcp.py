"""MCP 接入测试：令牌 scope、管理 API 与工具集。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import app.mcp.server as mcp_module
from app.api.deps import (
    build_database,
    build_group_service,
    build_mcp_token_repository,
    build_user_repository,
    get_current_user,
)
from app.auth.service import AuthService
from app.main import create_app
from app.memory.groups import ROLE_GROUP_MEMBER, GroupRepository
from app.memory.mcp_tokens import SCOPE_GROUP_WRITE, SCOPE_MEMBER_WRITE
from app.memory.users import ROLE_ADMIN, UserRecord, UserRepository
from app.services.mcp_token_service import McpTokenError, McpTokenService


def _make_admin(tmp_path: Path) -> tuple[UserRepository, UserRecord]:
    database = build_database()
    database.initialize()
    users = build_user_repository()
    admin = users.create(
        username="admin",
        display_name="管理员",
        email=None,
        password_hash="x",
        role=ROLE_ADMIN,
        created_at="2026-01-01T00:00:00+00:00",
    )
    return users, admin


def _make_member(users: UserRepository, username: str = "bob") -> UserRecord:
    return users.create(
        username=username,
        display_name=username.title(),
        email=None,
        password_hash="x",
        created_at="2026-01-01T00:00:00+00:00",
    )


def _token_service(users: UserRepository) -> McpTokenService:
    return McpTokenService(build_mcp_token_repository(), users)


async def _call(server: MCPServer, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    result = cast(Any, await server.call_tool(name, args))
    if getattr(result, "isError", False):
        raise AssertionError(f"工具 {name} 调用失败")
    # MCP 2.x 把 list 返回值拆成多个 TextContent，逐块解析
    return [
        json.loads(part.text)
        for part in result.content
        if hasattr(part, "text") and part.text.strip()
    ]


async def test_token_issue_authenticate_and_scope(tmp_path: Path) -> None:
    users, admin = _make_admin(tmp_path)
    service = _token_service(users)

    record, raw = service.issue(
        user_id=admin.user_id, label="claude", scopes=(SCOPE_GROUP_WRITE,), actor=admin
    )
    assert "read" in record.scopes  # 写权限自动包含只读
    identity = service.authenticate(raw)
    assert identity is not None
    assert identity.user.user_id == admin.user_id
    assert identity.allows("read")
    assert identity.allows(SCOPE_GROUP_WRITE)
    assert not identity.allows(SCOPE_MEMBER_WRITE)
    with pytest.raises(McpTokenError):
        identity.require(SCOPE_MEMBER_WRITE)

    service.revoke(record.token_id, actor=admin)
    assert service.authenticate(raw) is None


async def test_token_cannot_be_issued_for_others_by_member(tmp_path: Path) -> None:
    users, admin = _make_admin(tmp_path)
    member = _make_member(users)
    service = _token_service(users)
    with pytest.raises(McpTokenError) as exc:
        service.issue(user_id=admin.user_id, label="x", scopes=("read",), actor=member)
    assert exc.value.status == 403


async def test_mcp_token_api(tmp_path: Path) -> None:
    _, admin = _make_admin(tmp_path)
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: admin
    client = TestClient(app)
    try:
        created = client.post(
            "/api/mcp-tokens",
            json={"label": "cursor", "scopes": ["read", "group:write"]},
        )
        assert created.status_code == 201, created.text
        payload = created.json()
        assert payload["token"].startswith("mcp-")
        assert set(payload["scopes"]) == {"read", "group:write"}

        listed = client.get("/api/mcp-tokens")
        assert listed.status_code == 200
        assert len(listed.json()["items"]) == 1

        revoked = client.delete(f"/api/mcp-tokens/{payload['token_id']}")
        assert revoked.status_code == 204
        assert client.get("/api/mcp-tokens").json()["items"][0]["revoked_at"]
    finally:
        app.dependency_overrides.clear()


async def test_mcp_tools_group_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """通过 MCP 协议调用工具：建组 → 拉人 → 查成员 → 移除。"""
    users, admin = _make_admin(tmp_path)
    member = _make_member(users)
    service = _token_service(users)
    _, raw = service.issue(
        user_id=admin.user_id,
        label="mcp-test",
        scopes=(SCOPE_GROUP_WRITE,),
        actor=admin,
    )
    monkeypatch.setenv("MCP_TOKEN", raw)

    database = build_database()
    group_repo = GroupRepository(database)
    group_service = build_group_service()
    monkeypatch.setattr(mcp_module, "build_mcp_token_service", lambda: service)
    monkeypatch.setattr(mcp_module, "build_group_service", lambda: group_service)
    monkeypatch.setattr(mcp_module, "build_user_repository", lambda: users)

    server = mcp_module.build_mcp_server()

    created = await _call(server, "create_group", {"name": "研发组", "description": "研发资料"})
    group_id = created[0]["group_id"]
    added = await _call(
        server,
        "add_group_member",
        {"group_id": group_id, "user_id": member.user_id, "role": ROLE_GROUP_MEMBER},
    )
    assert added[0]["user_id"] == member.user_id
    listed = await _call(server, "get_group_members", {"group_id": group_id})
    assert any(row["user_id"] == member.user_id for row in listed)
    await _call(server, "remove_group_member", {"group_id": group_id, "user_id": member.user_id})
    assert group_repo.get_member(group_id, member.user_id) is None


async def test_mcp_readonly_token_blocks_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    users, admin = _make_admin(tmp_path)
    service = _token_service(users)
    _, raw = service.issue(user_id=admin.user_id, label="ro", scopes=("read",), actor=admin)
    monkeypatch.setenv("MCP_TOKEN", raw)
    monkeypatch.setattr(mcp_module, "build_mcp_token_service", lambda: service)

    server = mcp_module.build_mcp_server()
    with pytest.raises(ToolError, match="group:write"):
        await server.call_tool("create_group", {"name": "不应创建"})


async def test_mcp_member_import_preview_and_confirm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """成员导入：预览不改数据，确认后建账号并入组。"""
    users, admin = _make_admin(tmp_path)
    service = _token_service(users)
    _, raw = service.issue(
        user_id=admin.user_id, label="import", scopes=(SCOPE_MEMBER_WRITE,), actor=admin
    )
    monkeypatch.setenv("MCP_TOKEN", raw)

    auth = AuthService(users)
    group_repo = GroupRepository(build_database())
    group = group_repo.create(
        name="新人组",
        description="",
        created_by=admin.user_id,
        created_at="2026-01-01T00:00:00+00:00",
    )

    monkeypatch.setattr(mcp_module, "build_mcp_token_service", lambda: service)
    monkeypatch.setattr(mcp_module, "build_user_repository", lambda: users)
    monkeypatch.setattr(mcp_module, "build_auth_service", lambda: auth)
    monkeypatch.setattr(mcp_module, "build_group_service", lambda: build_group_service())

    server = mcp_module.build_mcp_server()
    preview = await _call(
        server,
        "preview_import_members",
        {
            "members": [
                {
                    "username": "alice",
                    "display_name": "Alice",
                    "password": "strong-pass-123",
                }
            ],
            "group_assignments": [{"group_id": group.group_id, "username": "alice"}],
        },
    )
    assert preview[0]["will_create"] == 1
    assert preview[0]["will_assign"] == 1
    assert users.get_by_username("alice") is None  # 预览不写入

    confirmed = await _call(server, "confirm_import_members", {"token": preview[0]["token"]})
    assert len(confirmed[0]["created"]) == 1
    assert confirmed[0]["assigned"][0]["group_id"] == group.group_id
    assert users.get_by_username("alice") is not None


async def test_mcp_state_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """whoami / get_group / get_member：让 AI 先确认身份与现状。"""
    users, admin = _make_admin(tmp_path)
    member = _make_member(users, "carol")
    service = _token_service(users)
    _, raw = service.issue(
        user_id=admin.user_id,
        label="state",
        scopes=(SCOPE_GROUP_WRITE,),
        actor=admin,
    )
    monkeypatch.setenv("MCP_TOKEN", raw)

    group_service = build_group_service()
    monkeypatch.setattr(mcp_module, "build_mcp_token_service", lambda: service)
    monkeypatch.setattr(mcp_module, "build_group_service", lambda: group_service)
    monkeypatch.setattr(mcp_module, "build_user_repository", lambda: users)

    server = mcp_module.build_mcp_server()

    who = await _call(server, "whoami", {})
    assert who[0]["is_admin"] is True
    assert who[0]["can_group_write"] is True
    assert who[0]["can_member_write"] is False

    created = await _call(server, "create_group", {"name": "状态组"})
    group_id = created[0]["group_id"]
    detail = await _call(server, "get_group", {"group_id": group_id})
    assert detail[0]["name"] == "状态组"
    assert detail[0]["member_count"] == 1
    assert "members" not in detail[0]

    found = await _call(server, "get_member", {"username": "carol"})
    assert found[0]["display_name"] == "Carol"
    record = users.get_by_id(found[0]["user_id"])
    assert record is not None and record.user_id == member.user_id
