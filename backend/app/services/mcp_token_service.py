"""MCP 令牌服务：签发、吊销、鉴权与 scope 校验。

外部 AI 客户端用 ``MCP_TOKEN`` 环境变量接入；令牌所属成员即身份，
可见范围照旧按成员结算，scope 只决定「能调哪类工具」，不放宽数据权限。
默认 scope 只有 ``read``，写操作必须显式授予。
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from app.auth.tokens import token_digest
from app.memory.mcp_tokens import (
    ALL_SCOPES,
    SCOPE_READ,
    McpTokenRecord,
    McpTokenRepository,
    new_token_id,
)
from app.memory.repository import utc_now
from app.memory.users import UserRecord, UserRepository

KEY_PREFIX = "mcp"


class McpTokenError(Exception):
    def __init__(self, message: str, *, status: int = 400, code: str = "mcp_token_error") -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


@dataclass(frozen=True)
class McpIdentity:
    """一次 MCP 调用的身份：成员 + 该令牌被授予的 scope。"""

    user: UserRecord
    token_id: str
    scopes: tuple[str, ...]

    def allows(self, scope: str) -> bool:
        return scope in self.scopes

    def require(self, scope: str) -> None:
        if not self.allows(scope):
            raise McpTokenError(f"该令牌缺少 {scope} 权限", status=403, code="scope_denied")


class McpTokenService:
    def __init__(self, repository: McpTokenRepository, users: UserRepository) -> None:
        self._repository = repository
        self._users = users

    def issue(
        self, *, user_id: str, label: str, scopes: tuple[str, ...], actor: UserRecord
    ) -> tuple[McpTokenRecord, str]:
        if not actor.is_admin and actor.user_id != user_id:
            raise McpTokenError("只能给自己签发令牌", status=403, code="forbidden")
        user = self._users.get_by_id(user_id)
        if user is None:
            raise McpTokenError("成员不存在", status=404, code="user_not_found")
        if not user.is_active:
            raise McpTokenError("该成员已停用，不能签发令牌", status=400, code="user_disabled")
        clean = tuple(dict.fromkeys(scope for scope in scopes if scope in ALL_SCOPES))
        if not clean:
            raise McpTokenError("至少指定一个有效权限", status=422, code="invalid_scope")
        # read 是基础能力，授予任一写权限时自动包含
        granted = tuple(dict.fromkeys((SCOPE_READ, *clean)))
        raw = f"{KEY_PREFIX}-{secrets.token_urlsafe(32)}"
        token_id = new_token_id()
        self._repository.create(
            token_id=token_id,
            user_id=user_id,
            label=(label or "").strip()[:60],
            scopes=granted,
            token_hash=token_digest(raw),
            created_at=utc_now(),
        )
        record = self._repository.get(token_id)
        assert record is not None
        return record, raw

    def list_tokens(
        self, *, user_id: str, is_admin: bool, target_user_id: str | None = None
    ) -> list[McpTokenRecord]:
        if is_admin and target_user_id:
            return [t for t in self._repository.list_all() if t.user_id == target_user_id]
        return self._repository.list_for_user(user_id)

    def revoke(self, token_id: str, *, actor: UserRecord) -> None:
        record = self._repository.get(token_id)
        if record is None:
            raise McpTokenError("令牌不存在", status=404, code="not_found")
        if not actor.is_admin and record.user_id != actor.user_id:
            raise McpTokenError("无权吊销该令牌", status=403, code="forbidden")
        if not self._repository.revoke(token_id, utc_now()):
            raise McpTokenError("令牌已被吊销", status=409, code="already_revoked")

    def authenticate(self, raw_token: str) -> McpIdentity | None:
        raw = (raw_token or "").strip()
        if not raw:
            return None
        record = self._repository.find_by_hash(token_digest(raw))
        if record is None or not record.active:
            return None
        user = self._users.get_by_id(record.user_id)
        if user is None or not user.is_active:
            return None
        self._repository.touch(record.token_id, utc_now())
        return McpIdentity(user=user, token_id=record.token_id, scopes=record.scopes)
