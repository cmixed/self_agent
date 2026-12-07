"""MCP Server：让外部 AI 客户端管理成员与分组。

启动（stdio，供 Claude Desktop / Cursor 调用）：

    cd backend && MCP_TOKEN=mcp-xxx uv run python -m app.mcp.server

设计约束：

* 令牌所属成员即身份，可见范围照旧按成员结算（service 已做）；
* scope 只决定能调用哪类工具，不放宽数据权限；默认 read；
* 成员导入采用「预览 → 确认」两段式，沿用 app.transfer.preview 的 TTL token；
* 不在 MCP 层重写任何业务逻辑，全部复用既有 service。
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from collections.abc import AsyncIterator
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.api.deps import (
    build_auth_service,
    build_database,
    build_group_service,
    build_mcp_token_service,
    build_user_repository,
)
from app.auth.service import AuthError
from app.memory.groups import ROLE_GROUP_MANAGER, ROLE_GROUP_MEMBER
from app.memory.mcp_tokens import SCOPE_GROUP_WRITE, SCOPE_MEMBER_WRITE
from app.memory.users import ROLE_ADMIN, ROLE_MEMBER
from app.services.group_service import GroupError
from app.services.mcp_token_service import McpIdentity, McpTokenError
from app.transfer.preview import PreviewStore

_ENV_TOKEN = "MCP_TOKEN"

# 成员导入预览：进程内存、TTL 600s、一次性消费；重启后失效是预期行为。
_import_previews: PreviewStore[dict[str, Any]] = PreviewStore()


def _identity() -> McpIdentity:
    raw = os.environ.get(_ENV_TOKEN, "")
    identity = build_mcp_token_service().authenticate(raw)
    if identity is None:
        raise ToolError("MCP 令牌无效或已吊销：请设置有效的 MCP_TOKEN 环境变量")
    return identity


def _require(identity: McpIdentity, scope: str) -> None:
    """用 ToolError 抛出，确保错误原因能回传给 AI 客户端。"""
    try:
        identity.require(scope)
    except McpTokenError as exc:
        raise ToolError(exc.message) from exc


def _require_admin(identity: McpIdentity) -> None:
    if not identity.user.is_admin:
        raise ToolError("只有管理员可以通过 MCP 查看或修改成员")


def _error(exc: Exception) -> ToolError:
    message = getattr(exc, "message", None) or str(exc)
    return ToolError(message)


@contextlib.asynccontextmanager
async def _lifespan(_server: MCPServer) -> AsyncIterator[None]:
    await asyncio.to_thread(build_database().initialize)
    await asyncio.to_thread(build_auth_service().bootstrap)
    yield


def build_mcp_server() -> MCPServer:
    server = MCPServer(
        name="self-agent-team",
        instructions=(
            "团队知识库助手的成员与分组管理工具。先调 whoami 确认身份与权限，"
            "再用 list_* 了解现状，最后执行写操作。"
            "成员导入分两步：preview_import_members 给出预览，"
            "确认后调用 confirm_import_members。"
        ),
        lifespan=_lifespan,
    )

    # ---------- 只读工具 ----------

    @server.tool()
    def whoami() -> dict[str, Any]:
        """先查这个：当前令牌的成员身份、角色、是否为管理员、已授予的 scope。

        AI 应在任何写操作之前调用，据此判断自己能做什么，避免盲试被拒。
        """
        identity = _identity()
        user = identity.user
        return {
            "user_id": user.user_id,
            "username": user.username,
            "display_name": user.display_name,
            "role": user.role,
            "is_admin": user.is_admin,
            "scopes": list(identity.scopes),
            "can_group_write": identity.allows(SCOPE_GROUP_WRITE),
            "can_member_write": identity.allows(SCOPE_MEMBER_WRITE),
        }

    @server.tool()
    def list_groups() -> list[dict[str, Any]]:
        """列出当前成员可见的分组，含成员数与待审批数。"""
        identity = _identity()
        _require(identity, "read")
        return build_group_service().list_groups(identity.user)

    @server.tool()
    def get_group(group_id: str) -> dict[str, Any]:
        """查看单个分组详情（名称 / 说明 / 人数 / 待审批 / 我的角色），不含成员名单。"""
        identity = _identity()
        _require(identity, "read")
        groups = build_group_service().list_groups(identity.user)
        group = next((item for item in groups if item.get("group_id") == group_id), None)
        if group is None:
            raise ToolError("分组不存在或不可见")
        return {
            key: group.get(key)
            for key in (
                "group_id",
                "name",
                "description",
                "created_by_name",
                "member_count",
                "pending_count",
                "my_role",
                "can_manage",
            )
        }

    @server.tool()
    def get_member(user_id: str = "", username: str = "") -> dict[str, Any]:
        """按 user_id 或 username 查单个成员（仅管理员）；导入前用它确认是否已存在。"""
        identity = _identity()
        _require(identity, "read")
        _require_admin(identity)
        if not user_id and not username:
            raise ToolError("请提供 user_id 或 username")
        users = build_user_repository().list_all()
        user = next(
            (
                item
                for item in users
                if (user_id and item.user_id == user_id) or (username and item.username == username)
            ),
            None,
        )
        if user is None:
            raise ToolError("成员不存在")
        return {
            "user_id": user.user_id,
            "username": user.username,
            "display_name": user.display_name,
            "email": user.email,
            "role": user.role,
            "status": user.status,
            "created_at": user.created_at,
            "last_login_at": user.last_login_at,
        }

    @server.tool()
    def list_members() -> list[dict[str, Any]]:
        """列出全部成员（仅管理员）。返回 user_id / 用户名 / 显示名 / 角色 / 状态。"""
        identity = _identity()
        _require(identity, "read")
        _require_admin(identity)
        return [
            {
                "user_id": user.user_id,
                "username": user.username,
                "display_name": user.display_name,
                "email": user.email,
                "role": user.role,
                "status": user.status,
            }
            for user in build_user_repository().list_all()
        ]

    @server.tool()
    def get_group_members(group_id: str) -> list[dict[str, Any]]:
        """查看某分组的成员名单；非组内成员只能看到空列表。"""
        identity = _identity()
        _require(identity, "read")
        groups = build_group_service().list_groups(identity.user)
        group = next((item for item in groups if item.get("group_id") == group_id), None)
        if group is None:
            raise ToolError("分组不存在或不可见")
        return group.get("members", [])  # type: ignore[return-value]

    # ---------- 分组写工具 ----------

    @server.tool()
    def create_group(name: str, description: str = "") -> dict[str, Any]:
        """创建分组；建组人自动成为组内编辑者。需要 group:write 权限。"""
        identity = _identity()
        _require(identity, SCOPE_GROUP_WRITE)
        try:
            record = build_group_service().create(
                name=name, description=description, user=identity.user
            )
        except GroupError as exc:
            raise _error(exc) from exc
        return {
            "group_id": record.group_id,
            "name": record.name,
            "description": record.description,
        }

    @server.tool()
    def update_group(
        group_id: str, name: str | None = None, description: str | None = None
    ) -> dict[str, Any]:
        """修改分组名称或说明。需要 group:write 权限。"""
        identity = _identity()
        _require(identity, SCOPE_GROUP_WRITE)
        try:
            record = build_group_service().update(
                group_id, name=name, description=description, user=identity.user
            )
        except GroupError as exc:
            raise _error(exc) from exc
        return {"group_id": record.group_id, "name": record.name, "description": record.description}

    @server.tool()
    def add_group_member(group_id: str, user_id: str, role: str = "member") -> dict[str, Any]:
        """把已有成员加入分组；role 为 manager 或 member。需要 group:write 权限。"""
        identity = _identity()
        _require(identity, SCOPE_GROUP_WRITE)
        if role not in (ROLE_GROUP_MANAGER, ROLE_GROUP_MEMBER):
            raise ToolError("role 只能是 manager 或 member")
        try:
            record = build_group_service().add_member(
                group_id, user_id=user_id, role=role, actor=identity.user
            )
        except GroupError as exc:
            raise _error(exc) from exc
        return {"group_id": record.group_id, "user_id": record.user_id, "role": record.role}

    @server.tool()
    def remove_group_member(group_id: str, user_id: str) -> dict[str, str]:
        """从分组移除成员；不能移除最后一个编辑者。需要 group:write 权限。"""
        identity = _identity()
        _require(identity, SCOPE_GROUP_WRITE)
        try:
            build_group_service().remove_member(group_id, user_id=user_id, actor=identity.user)
        except GroupError as exc:
            raise _error(exc) from exc
        return {"group_id": group_id, "user_id": user_id, "removed": "true"}

    @server.tool()
    def set_group_role(group_id: str, user_id: str, role: str) -> dict[str, str]:
        """调整组内成员角色（manager / member）。需要 group:write 权限。"""
        identity = _identity()
        _require(identity, SCOPE_GROUP_WRITE)
        if role not in (ROLE_GROUP_MANAGER, ROLE_GROUP_MEMBER):
            raise ToolError("role 只能是 manager 或 member")
        try:
            build_group_service().set_role(
                group_id, user_id=user_id, role=role, actor=identity.user
            )
        except GroupError as exc:
            raise _error(exc) from exc
        return {"group_id": group_id, "user_id": user_id, "role": role}

    # ---------- 成员导入（预览 → 确认）----------

    @server.tool()
    async def preview_import_members(
        members: list[dict[str, Any]],
        group_assignments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """预览成员导入，不写入任何数据。

        members: 每项含 username、display_name、email(可选)、role(admin/member，默认 member)、
        password(可选，省略则自动生成 16 位随机口令)。
        group_assignments: 每项含 group_id 与 user_id 或 username，role(manager/member)。

        返回 token 与逐项计划（新建 / 跳过 / 入组）；把预览念给用户确认后，
        调用 confirm_import_members(token)。需要 member:write 权限。
        """
        identity = _identity()
        _require(identity, SCOPE_MEMBER_WRITE)
        _require_admin(identity)

        users = build_user_repository().list_all()
        by_username = {user.username: user for user in users if user.username}
        by_email = {user.email: user for user in users if user.email}

        plans: list[dict[str, Any]] = []
        seen_usernames: set[str] = set()
        for item in members:
            username = str(item.get("username") or "").strip()
            if not username:
                raise ToolError("每个成员必须有 username")
            email = str(item.get("email") or "").strip() or None
            role = str(item.get("role") or ROLE_MEMBER)
            if role not in (ROLE_ADMIN, ROLE_MEMBER):
                raise ToolError("role 只能是 admin 或 member")
            duplicate = (
                username in by_username
                or username in seen_usernames
                or (bool(email) and email in by_email)
            )
            password = str(item.get("password") or "")
            if not password:
                import secrets

                password = secrets.token_urlsafe(12)
            plans.append(
                {
                    "action": "skip" if duplicate else "create",
                    "username": username,
                    "display_name": str(item.get("display_name") or username).strip(),
                    "email": email,
                    "role": role,
                    "password": password,
                    "reason": "用户名或邮箱已存在" if duplicate else None,
                }
            )
            seen_usernames.add(username)

        groups = build_group_service().list_groups(identity.user)
        known_groups = {str(item["group_id"]) for item in groups}
        assignments: list[dict[str, Any]] = []
        for item in group_assignments or []:
            group_id = str(item.get("group_id") or "").strip()
            if group_id not in known_groups:
                raise ToolError(f"分组不存在或不可见：{group_id}")
            user_id = str(item.get("user_id") or "").strip()
            username = str(item.get("username") or "").strip()
            if not user_id and username:
                existing = by_username.get(username)
                if existing is not None:
                    user_id = existing.user_id
                else:
                    planned = next((plan for plan in plans if plan["username"] == username), None)
                    if planned and planned["action"] == "create":
                        user_id = f"@new:{username}"
            if not user_id:
                raise ToolError("分组分配必须指定 user_id 或 username")
            role = str(item.get("role") or ROLE_GROUP_MEMBER)
            if role not in (ROLE_GROUP_MANAGER, ROLE_GROUP_MEMBER):
                raise ToolError("组内 role 只能是 manager 或 member")
            assignments.append({"group_id": group_id, "user_id": user_id, "role": role})

        preview = await _import_previews.put(
            {"plans": plans, "assignments": assignments, "actor_id": identity.user.user_id}
        )
        return {
            "token": preview.token,
            "expires_in": int(_import_previews.ttl_seconds),
            "will_create": len([plan for plan in plans if plan["action"] == "create"]),
            "will_skip": len([plan for plan in plans if plan["action"] == "skip"]),
            "will_assign": len(assignments),
            "plans": [
                {key: value for key, value in plan.items() if key != "password"} for plan in plans
            ],
            "assignments": assignments,
            "note": "随机口令只在确认结果中返回一次；请转交给成员本人。",
        }

    @server.tool()
    async def confirm_import_members(token: str) -> dict[str, Any]:
        """执行已确认的成员导入预览；token 一次性使用，10 分钟内有效。"""
        identity = _identity()
        _require(identity, SCOPE_MEMBER_WRITE)
        payload = await _import_previews.pop(token, expired_message="预览已过期，请重新生成")
        if payload.get("actor_id") != identity.user.user_id:
            raise ToolError("该预览由其他成员生成，无权确认")

        created: list[dict[str, Any]] = []
        failed: list[dict[str, str]] = []
        id_map: dict[str, str] = {}
        auth = build_auth_service()
        for plan in payload.get("plans", []):
            if plan.get("action") != "create":
                continue
            try:
                user = auth.create_member(
                    username=plan["username"],
                    display_name=plan["display_name"],
                    email=plan.get("email"),
                    password=plan["password"],
                    role=plan["role"],
                )
                id_map[plan["username"]] = user.user_id
                created.append(
                    {
                        "user_id": user.user_id,
                        "username": user.username,
                        "password": plan["password"],
                    }
                )
            except AuthError as exc:
                failed.append({"username": plan["username"], "error": exc.message})

        assigned: list[dict[str, str]] = []
        assign_failed: list[dict[str, str]] = []
        groups = build_group_service()
        for item in payload.get("assignments", []):
            user_id = item["user_id"]
            if user_id.startswith("@new:"):
                user_id = id_map.get(user_id[len("@new:") :], "")
            if not user_id:
                assign_failed.append({"group_id": item["group_id"], "error": "对应成员未创建成功"})
                continue
            try:
                groups.add_member(
                    item["group_id"],
                    user_id=user_id,
                    role=item["role"],
                    actor=identity.user,
                )
                assigned.append({"group_id": item["group_id"], "user_id": user_id})
            except GroupError as exc:
                assign_failed.append({"group_id": item["group_id"], "error": exc.message})

        return {
            "created": created,
            "create_failed": failed,
            "assigned": assigned,
            "assign_failed": assign_failed,
            "note": "逐条执行，不回滚已成功项；失败项可修正后重新导入。",
        }

    return server


def main() -> None:
    """stdio 入口：由 AI 客户端拉起，令牌从环境变量读取。"""
    if not os.environ.get(_ENV_TOKEN):
        raise SystemExit(f"缺少环境变量 {_ENV_TOKEN}；请先在系统中签发 MCP 令牌")
    build_mcp_server().run(transport="stdio")


if __name__ == "__main__":
    main()
