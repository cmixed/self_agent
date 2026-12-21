"""成员与登录态仓储（团队版，方案A：单团队多成员）。

表结构见 ``app/memory/sqlite.py``：``users`` / ``auth_tokens`` / ``auth_email_codes``。
本模块只负责 SQL 与行映射，业务判断放在 ``app/auth/service.py``。
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Any

from app.memory.sqlite import SqliteDatabase

ROLE_ADMIN = "admin"
ROLE_MEMBER = "member"
STATUS_ACTIVE = "active"
STATUS_DISABLED = "disabled"

# 邮箱验证码用途：同一账号每个用途各自一条码、各自冷却，互不顶掉。
PURPOSE_PASSWORD_RESET = "password_reset"
PURPOSE_EMAIL_LOGIN = "email_login"
PURPOSE_BIND_EMAIL = "bind_email"


@dataclass(frozen=True)
class UserRecord:
    user_id: str
    username: str | None
    display_name: str
    email: str | None
    role: str
    status: str
    created_at: str
    last_login_at: str | None
    # 头像文件名；None = 没上传过（前端回退到首字母）
    avatar: str | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def is_active(self) -> bool:
        return self.status == STATUS_ACTIVE


def _row_to_user(row: sqlite3.Row | None) -> UserRecord | None:
    if row is None:
        return None
    keys = row.keys()
    return UserRecord(
        user_id=str(row["user_id"]),
        username=(row["username"] if "username" in keys else None),
        display_name=str(row["display_name"] or row["user_id"]),
        email=(row["email"] if "email" in keys else None),
        role=str(row["role"] if "role" in keys else ROLE_MEMBER),
        status=str(row["status"] if "status" in keys else STATUS_ACTIVE),
        created_at=str(row["created_at"]),
        last_login_at=(row["last_login_at"] if "last_login_at" in keys else None),
        avatar=(row["avatar"] if "avatar" in keys else None) or None,
    )


# uid 只允许字母与数字：它会出现在接口 URL、日志、头像文件名与运维脚本里，
# 连字符/下划线/空白都容易在复制粘贴与命令行里被误读或截断。
USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{8,32}$")


def is_valid_user_id(value: str) -> bool:
    """uid 形状校验：字母 + 数字，8–32 位。"""
    return bool(USER_ID_PATTERN.fullmatch(value or ""))


def new_user_id() -> str:
    """生成 uid：``u`` + 12 位十六进制，例如 ``u3f9a1c7d2e0b``。"""
    return f"u{uuid.uuid4().hex[:12]}"


# 服务层没有调用者身份时（内部脚本、单元测试）落库的占位 uid。
# 必须与 ``new_user_id()`` 同一形状：它会写进 users 表并参与 uid 规整，
# 带连字符的旧占位值（``local-user``）已经被历史迁移改写过了。
UNATTRIBUTED_USER_ID = "usystem000000"


@dataclass(frozen=True)
class AccountPurge:
    """注销账号的结果：承接资产的成员、被删任务的 id、各表清理行数。"""

    successor_id: str
    task_ids: list[str]
    counts: dict[str, int]


class UserRepository:
    """成员、令牌、重置验证码的持久化操作。"""

    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    # ---------- 成员 ----------

    def get_by_id(self, user_id: str) -> UserRecord | None:
        with self._database.connect() as connection:
            row = connection.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return _row_to_user(row)

    def get_by_username(self, username: str) -> UserRecord | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE lower(username) = lower(?)", (username.strip(),)
            ).fetchone()
        return _row_to_user(row)

    def get_by_email(self, email: str) -> UserRecord | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE lower(email) = lower(?)", (email.strip(),)
            ).fetchone()
        return _row_to_user(row)

    def list_all(self) -> list[UserRecord]:
        with self._database.connect() as connection:
            rows = connection.execute("SELECT * FROM users ORDER BY created_at ASC").fetchall()
        return [user for user in (_row_to_user(row) for row in rows) if user]

    def count_admins(self) -> int:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role = ? AND status = ?",
                (ROLE_ADMIN, STATUS_ACTIVE),
            ).fetchone()
        return int(row["n"]) if row else 0

    def create(
        self,
        *,
        username: str,
        display_name: str,
        email: str | None,
        password_hash: str,
        role: str = ROLE_MEMBER,
        user_id: str | None = None,
        created_at: str,
    ) -> UserRecord:
        resolved_id = user_id or new_user_id()
        with self._database.connect() as connection:
            connection.execute(
                """
                INSERT INTO users (
                    user_id, display_name, created_at,
                    username, email, password_hash, role, status, last_login_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    resolved_id,
                    display_name,
                    created_at,
                    username,
                    email,
                    password_hash,
                    role,
                    STATUS_ACTIVE,
                ),
            )
            connection.commit()
        record = self.get_by_id(resolved_id)
        assert record is not None
        return record

    def update_profile(
        self, user_id: str, *, display_name: str | None = None, email: str | None = None
    ) -> None:
        fields: list[str] = []
        params: list[object] = []
        if display_name is not None:
            fields.append("display_name = ?")
            params.append(display_name)
        if email is not None:
            fields.append("email = ?")
            params.append(email or None)
        if not fields:
            return
        params.append(user_id)
        with self._database.connect() as connection:
            connection.execute(f"UPDATE users SET {', '.join(fields)} WHERE user_id = ?", params)
            connection.commit()

    def update_credentials(
        self,
        user_id: str,
        *,
        username: str | None = None,
        password_hash: str | None = None,
    ) -> None:
        fields: list[str] = []
        params: list[object] = []
        if username is not None:
            fields.append("username = ?")
            params.append(username)
        if password_hash is not None:
            fields.append("password_hash = ?")
            params.append(password_hash)
        if not fields:
            return
        params.append(user_id)
        with self._database.connect() as connection:
            connection.execute(f"UPDATE users SET {', '.join(fields)} WHERE user_id = ?", params)
            connection.commit()

    def set_avatar(self, user_id: str, avatar: str | None) -> None:
        """写入 / 清空头像文件名。文件本身的删除由服务层负责。"""
        with self._database.connect() as connection:
            connection.execute("UPDATE users SET avatar = ? WHERE user_id = ?", (avatar, user_id))
            connection.commit()

    def set_role(self, user_id: str, role: str) -> None:
        with self._database.connect() as connection:
            connection.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, user_id))
            connection.commit()

    def set_status(self, user_id: str, status: str) -> None:
        with self._database.connect() as connection:
            connection.execute("UPDATE users SET status = ? WHERE user_id = ?", (status, user_id))
            connection.commit()

    def touch_login(self, user_id: str, now: str) -> None:
        with self._database.connect() as connection:
            connection.execute(
                "UPDATE users SET last_login_at = ? WHERE user_id = ?", (now, user_id)
            )
            connection.commit()

    def get_password_hash(self, user_id: str) -> str | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT password_hash FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return (row["password_hash"] if row else None) or None

    # ---------- 登录令牌 ----------

    def create_token(self, *, user_id: str, digest: str, created_at: str, expires_at: str) -> None:
        with self._database.connect() as connection:
            connection.execute(
                "INSERT INTO auth_tokens (token_hash, user_id, created_at, expires_at) "
                "VALUES (?, ?, ?, ?)",
                (digest, user_id, created_at, expires_at),
            )
            connection.commit()

    def find_token(self, digest: str) -> tuple[str, str] | None:
        """返回 ``(user_id, expires_at)``；令牌不存在时返回 None。"""
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT user_id, expires_at FROM auth_tokens WHERE token_hash = ?", (digest,)
            ).fetchone()
        if row is None:
            return None
        return str(row["user_id"]), str(row["expires_at"])

    def delete_token(self, digest: str) -> None:
        with self._database.connect() as connection:
            connection.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (digest,))
            connection.commit()

    def delete_tokens_for_user(self, user_id: str) -> None:
        with self._database.connect() as connection:
            connection.execute("DELETE FROM auth_tokens WHERE user_id = ?", (user_id,))
            connection.commit()

    def purge_expired_tokens(self, now: str) -> int:
        with self._database.connect() as connection:
            cursor = connection.execute("DELETE FROM auth_tokens WHERE expires_at <= ?", (now,))
            connection.commit()
            return int(cursor.rowcount or 0)

    # ---------- 邮箱验证码 ----------

    def create_email_code(
        self,
        *,
        user_id: str,
        purpose: str,
        digest: str,
        target: str | None,
        created_at: str,
        expires_at: str,
    ) -> None:
        """写入验证码；同一账号同一用途只留最新一条，发新码即作废旧码。"""
        with self._database.connect() as connection:
            connection.execute(
                "DELETE FROM auth_email_codes WHERE user_id = ? AND purpose = ?",
                (user_id, purpose),
            )
            connection.execute(
                "INSERT INTO auth_email_codes "
                "(user_id, purpose, code_hash, target, created_at, expires_at, used_at, attempts) "
                "VALUES (?, ?, ?, ?, ?, ?, NULL, 0)",
                (user_id, purpose, digest, target, created_at, expires_at),
            )
            connection.commit()

    def get_email_code(self, user_id: str, purpose: str) -> dict[str, Any] | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM auth_email_codes WHERE user_id = ? AND purpose = ?",
                (user_id, purpose),
            ).fetchone()
        if row is None:
            return None
        return {
            "code_hash": row["code_hash"],
            "target": row["target"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "used_at": row["used_at"],
            "attempts": int(row["attempts"]),
        }

    def delete_email_code(self, user_id: str, purpose: str) -> None:
        """发送失败时清掉刚写入的验证码，避免留下用户收不到的码。"""
        with self._database.connect() as connection:
            connection.execute(
                "DELETE FROM auth_email_codes WHERE user_id = ? AND purpose = ?",
                (user_id, purpose),
            )
            connection.commit()

    def bump_email_code_attempts(self, user_id: str, purpose: str) -> None:
        with self._database.connect() as connection:
            connection.execute(
                "UPDATE auth_email_codes SET attempts = attempts + 1 "
                "WHERE user_id = ? AND purpose = ?",
                (user_id, purpose),
            )
            connection.commit()

    def consume_email_code(self, user_id: str, purpose: str, now: str) -> None:
        with self._database.connect() as connection:
            connection.execute(
                "UPDATE auth_email_codes SET used_at = ? WHERE user_id = ? AND purpose = ?",
                (now, user_id, purpose),
            )
            connection.commit()

    # ---------- 注销 ----------

    def purge(self, user_id: str, *, successor_id: str) -> AccountPurge:
        """注销成员：删掉个人数据，把名下资产转给 ``successor_id``。

        单事务完成——「任务删了但用户还在」这类半截状态比拒绝删除更难收拾。

        资产（知识库 / 资料集 / 分组）**转交而不是删除**：库里的文档与共享关系
        都是团队资产，跟着账号一起消失等于误删别人的资料。个人数据（任务、记忆、
        偏好、密钥、令牌、组关系、生效中的共享授予、提案）一律清掉，其中任务行
        删除后 ``task_runs`` 由外键级联。
        """
        with self._database.connect() as connection:
            task_rows = connection.execute(
                "SELECT task_id FROM tasks WHERE user_id = ?", (user_id,)
            ).fetchall()
            task_ids = [str(row["task_id"]) for row in task_rows]

            counts: dict[str, int] = {}
            transfers = (
                ("knowledge_bases", "UPDATE knowledge_bases SET owner_id = ? WHERE owner_id = ?"),
                ("collections", "UPDATE collections SET owner_id = ? WHERE owner_id = ?"),
                ("team_groups", "UPDATE team_groups SET created_by = ? WHERE created_by = ?"),
            )
            for key, statement in transfers:
                cursor = connection.execute(statement, (successor_id, user_id))
                counts[key] = int(cursor.rowcount or 0)

            deletions = (
                ("shares", "DELETE FROM kb_shares WHERE subject_type = 'user' AND subject_id = ?"),
                ("group_members", "DELETE FROM team_group_members WHERE user_id = ?"),
                ("proposals", "DELETE FROM op_proposals WHERE actor_id = ?"),
                ("tasks", "DELETE FROM tasks WHERE user_id = ?"),
                ("memories", "DELETE FROM memories WHERE user_id = ?"),
                ("preferences", "DELETE FROM user_preferences WHERE user_id = ?"),
                ("api_keys", "DELETE FROM api_keys WHERE user_id = ?"),
                ("mcp_tokens", "DELETE FROM mcp_tokens WHERE user_id = ?"),
                ("auth_tokens", "DELETE FROM auth_tokens WHERE user_id = ?"),
                ("email_codes", "DELETE FROM auth_email_codes WHERE user_id = ?"),
            )
            for key, statement in deletions:
                cursor = connection.execute(statement, (user_id,))
                counts[key] = int(cursor.rowcount or 0)

            connection.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            connection.commit()
        return AccountPurge(successor_id=successor_id, task_ids=task_ids, counts=counts)

    def first_admin_excluding(self, user_id: str) -> UserRecord | None:
        """最早的、仍可用的其他管理员：注销时承接资产的兜底人选。"""
        with self._database.connect() as connection:
            row = connection.execute(
                """SELECT * FROM users
                    WHERE role = ? AND status = ? AND user_id != ?
                    ORDER BY created_at ASC LIMIT 1""",
                (ROLE_ADMIN, STATUS_ACTIVE, user_id),
            ).fetchone()
        return _row_to_user(row)
