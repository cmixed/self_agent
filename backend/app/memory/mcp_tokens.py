"""MCP 专用令牌仓储：外部 AI 客户端接入鉴权。

令牌只存 sha256 摘要；``scopes`` 以 JSON 数组字符串存储，取值见
``app.services.mcp_token_service.SCOPES``。与 api_keys 分开存放，避免
「一个密钥打通所有接口」——MCP 默认只读，写权限需显式授予。
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass

from app.memory.sqlite import SqliteDatabase

SCOPE_READ = "read"
SCOPE_GROUP_WRITE = "group:write"
SCOPE_MEMBER_WRITE = "member:write"
ALL_SCOPES = (SCOPE_READ, SCOPE_GROUP_WRITE, SCOPE_MEMBER_WRITE)


@dataclass(frozen=True)
class McpTokenRecord:
    token_id: str
    user_id: str
    label: str
    scopes: tuple[str, ...]
    created_at: str
    last_used_at: str | None
    revoked_at: str | None

    @property
    def active(self) -> bool:
        return not self.revoked_at

    def allows(self, scope: str) -> bool:
        return scope in self.scopes


def _row_to_token(row: sqlite3.Row | None) -> McpTokenRecord | None:
    if row is None:
        return None
    try:
        raw = json.loads(row["scopes"] or "[]")
        scopes = tuple(str(item) for item in raw if isinstance(item, str))
    except ValueError, TypeError:
        scopes = (SCOPE_READ,)
    if not scopes:
        scopes = (SCOPE_READ,)
    return McpTokenRecord(
        token_id=str(row["token_id"]),
        user_id=str(row["user_id"]),
        label=str(row["label"] or ""),
        scopes=scopes,
        created_at=str(row["created_at"]),
        last_used_at=row["last_used_at"],
        revoked_at=row["revoked_at"],
    )


def new_token_id() -> str:
    return f"mcp-{uuid.uuid4().hex[:12]}"


class McpTokenRepository:
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    def create(
        self,
        *,
        token_id: str,
        user_id: str,
        label: str,
        scopes: tuple[str, ...],
        token_hash: str,
        created_at: str,
    ) -> None:
        with self._database.connect() as connection:
            connection.execute(
                "INSERT INTO mcp_tokens (token_id, user_id, label, scopes, token_hash, "
                "created_at, last_used_at, revoked_at) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)",
                (
                    token_id,
                    user_id,
                    label,
                    json.dumps(list(scopes), ensure_ascii=False),
                    token_hash,
                    created_at,
                ),
            )
            connection.commit()

    def list_for_user(self, user_id: str) -> list[McpTokenRecord]:
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM mcp_tokens WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
            ).fetchall()
        return [record for record in (_row_to_token(row) for row in rows) if record]

    def list_all(self) -> list[McpTokenRecord]:
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM mcp_tokens ORDER BY created_at DESC"
            ).fetchall()
        return [record for record in (_row_to_token(row) for row in rows) if record]

    def find_by_hash(self, token_hash: str) -> McpTokenRecord | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM mcp_tokens WHERE token_hash = ?", (token_hash,)
            ).fetchone()
        return _row_to_token(row)

    def get(self, token_id: str) -> McpTokenRecord | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM mcp_tokens WHERE token_id = ?", (token_id,)
            ).fetchone()
        return _row_to_token(row)

    def revoke(self, token_id: str, revoked_at: str) -> bool:
        with self._database.connect() as connection:
            cursor = connection.execute(
                "UPDATE mcp_tokens SET revoked_at = ? WHERE token_id = ? AND revoked_at IS NULL",
                (revoked_at, token_id),
            )
            connection.commit()
            return bool(cursor.rowcount)

    def touch(self, token_id: str, used_at: str) -> None:
        with self._database.connect() as connection:
            connection.execute(
                "UPDATE mcp_tokens SET last_used_at = ? WHERE token_id = ?", (used_at, token_id)
            )
            connection.commit()
