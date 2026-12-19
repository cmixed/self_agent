"""登录、登出、改密与邮箱验证码重置。

设计要点（对应「团队版」改造）：
- 账号 = 用户名（或邮箱）+ 口令；口令只存 PBKDF2 散列。
- 登录令牌不落明文：库里只存 sha256 摘要，退出即删除。
- 重置密码走邮箱验证码：一次性、10 分钟有效、错误 5 次作废。
- 首次启动自动创建管理员：新库直接生成 uid（``u`` + 12 位十六进制）；
  旧库里的默认用户（``DEFAULT_USER_ID``）会被就地升级为首个管理员，历史数据不丢。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil

from app.auth.passwords import PasswordError, hash_password, needs_rehash, verify_password
from app.auth.tokens import new_reset_code, new_token, reset_code_digest, token_digest
from app.core.config import Settings, get_settings
from app.memory.repository import utc_now
from app.memory.users import (
    ROLE_ADMIN,
    ROLE_MEMBER,
    STATUS_ACTIVE,
    STATUS_DISABLED,
    UserRecord,
    UserRepository,
    is_valid_user_id,
    new_user_id,
)
from app.services.email_service import EmailError, EmailNotConfiguredError

# 与 email_service 保持一致的保守校验：只接受常见 ASCII 地址，拒绝换行。
_EMAIL_RE = re.compile(
    r"^(?=.{3,254}$)"
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
    r"(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)


class AuthError(Exception):
    """登录/重置流程中的可预期错误；``code`` 用于前端提示与测试断言。"""

    def __init__(self, message: str, *, code: str = "auth_failed", status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


@dataclass(frozen=True)
class LoginResult:
    token: str
    expires_at: str
    user: UserRecord


@dataclass(frozen=True)
class ResetRequestOutcome:
    """验证码请求结果：是否真的发出、掩码邮箱、冷却剩余秒数。"""

    sent: bool
    email_hint: str | None = None
    retry_after: int = 0


class AuthService:
    def __init__(
        self,
        repository: UserRepository,
        settings: Settings | None = None,
        *,
        email_service: object | None = None,
    ) -> None:
        self._repository = repository
        self._settings = settings or get_settings()
        self._email_service = email_service

    # ---------- 初始化 ----------

    def bootstrap(self) -> UserRecord:
        """确保至少有一个管理员。

        旧库里的默认用户（``settings.default_user_id``，如 ``local-user``）
        会被**就地升级**为管理员，这样历史任务、记忆、预设都不与新账号割裂。
        新库则不沿用这个字面量：uid 一律由 ``new_user_id()`` 生成（字母 + 数字）。
        """
        admins = [user for user in self._repository.list_all() if user.is_admin and user.is_active]
        if admins:
            return admins[0]

        username = self._settings.auth_admin_username.strip() or "admin"
        password = self._settings.auth_admin_password.get_secret_value()
        email = self._settings.auth_admin_email.strip() or None
        password_hash = hash_password(password)
        now = utc_now()

        anchor = self._settings.default_user_id.strip()
        legacy = self._repository.get_by_id(anchor) if anchor else None
        if legacy is not None:
            self._repository.update_credentials(
                legacy.user_id, username=username, password_hash=password_hash
            )
            self._repository.set_role(legacy.user_id, ROLE_ADMIN)
            self._repository.set_status(legacy.user_id, STATUS_ACTIVE)
            self._repository.update_profile(
                legacy.user_id,
                display_name=legacy.display_name or username,
                email=email,
            )
            upgraded = self._repository.get_by_id(legacy.user_id)
            assert upgraded is not None
            return upgraded

        # 锚点显式配置且形状合规时按它建（Docker / 单机部署可指定固定 uid）；
        # 留空或仍残留旧值（如 local-user）则生成新 id，避免把历史字面量带进新库。
        user_id = anchor if is_valid_user_id(anchor) else new_user_id()
        return self._repository.create(
            username=username,
            display_name=username,
            email=email,
            password_hash=password_hash,
            role=ROLE_ADMIN,
            user_id=user_id,
            created_at=now,
        )

    # ---------- 登录 / 登出 ----------

    def login(self, account: str, password: str) -> LoginResult:
        account = (account or "").strip()
        if not account or not password:
            raise AuthError("请输入账号与密码", code="invalid_input", status=400)

        user = self._repository.get_by_username(account) or self._repository.get_by_email(account)
        stored = self._repository.get_password_hash(user.user_id) if user else None
        if user is None or not verify_password(password, stored):
            # 账号不存在与密码错误返回同一提示，避免枚举
            raise AuthError("账号或密码不正确", code="invalid_credentials", status=401)
        if not user.is_active:
            raise AuthError("该账号已被停用，请联系管理员", code="account_disabled", status=403)

        if needs_rehash(stored):
            self._repository.update_credentials(user.user_id, password_hash=hash_password(password))

        return self._issue_token(user)

    def _issue_token(self, user: UserRecord) -> LoginResult:
        token = new_token()
        now = datetime.now(UTC)
        expires_at = (now + timedelta(hours=self._settings.auth_token_ttl_hours)).isoformat()
        self._repository.purge_expired_tokens(now.isoformat())
        self._repository.create_token(
            user_id=user.user_id,
            digest=token_digest(token),
            created_at=now.isoformat(),
            expires_at=expires_at,
        )
        self._repository.touch_login(user.user_id, now.isoformat())
        refreshed = self._repository.get_by_id(user.user_id) or user
        return LoginResult(token=token, expires_at=expires_at, user=refreshed)

    # ---------- 自助注册 ----------

    def register(
        self,
        *,
        username: str,
        display_name: str = "",
        email: str | None = None,
        password: str,
    ) -> LoginResult:
        """开放注册：新账号固定为 member / active，注册成功直接签发登录令牌。"""
        if not self._settings.auth_allow_registration:
            raise AuthError(
                "当前未开放自助注册，请联系管理员添加账号",
                code="registration_disabled",
                status=403,
            )

        resolved_username = _validate_username(username)
        if self._repository.get_by_username(resolved_username) is not None:
            raise AuthError("用户名已存在", code="username_taken", status=409)

        resolved_email = _normalize_email(email)
        if resolved_email and self._repository.get_by_email(resolved_email) is not None:
            raise AuthError("邮箱已被占用", code="email_taken", status=409)

        resolved_display = _validate_display_name(display_name, fallback=resolved_username)
        try:
            password_hash = hash_password(password)
        except PasswordError as exc:
            raise AuthError(str(exc), code="weak_password", status=400) from exc

        user = self._repository.create(
            username=resolved_username,
            display_name=resolved_display,
            email=resolved_email,
            password_hash=password_hash,
            role=ROLE_MEMBER,
            created_at=utc_now(),
        )
        return self._issue_token(user)

    def resolve_token(self, token: str) -> UserRecord | None:
        """令牌 → 成员；过期、停用、删除一律返回 None。"""
        if not token:
            return None
        found = self._repository.find_token(token_digest(token))
        if found is None:
            return None
        user_id, expires_at = found
        try:
            if datetime.fromisoformat(expires_at) <= datetime.now(UTC):
                self._repository.delete_token(token_digest(token))
                return None
        except ValueError:
            self._repository.delete_token(token_digest(token))
            return None
        user = self._repository.get_by_id(user_id)
        if user is None or not user.is_active:
            return None
        return user

    def logout(self, token: str) -> None:
        if token:
            self._repository.delete_token(token_digest(token))

    # ---------- 改密 ----------

    def change_password(self, user_id: str, old_password: str, new_password: str) -> None:
        stored = self._repository.get_password_hash(user_id)
        if not verify_password(old_password, stored):
            raise AuthError("原密码不正确", code="invalid_credentials", status=400)
        try:
            self._repository.update_credentials(user_id, password_hash=hash_password(new_password))
        except PasswordError as exc:
            raise AuthError(str(exc), code="weak_password", status=400) from exc
        # 改密后踢掉其它设备的登录态
        self._repository.delete_tokens_for_user(user_id)

    def update_self(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        username: str | None = None,
        current_password: str | None = None,
    ) -> UserRecord:
        """自己改自己的资料。

        识别基准始终是 ``user_id``：改昵称、改登录名都不动主键，所以任务、共享、
        分组里的引用不会断（它们存的是 user_id，不是名字）。

        改登录名时必须带当前密码——会话被盗后不能直接把入口凭证改掉。
        """
        user = self._repository.get_by_id(user_id)
        if user is None:
            raise AuthError("成员不存在", code="not_found", status=404)

        changed_username = False
        resolved_username: str | None = None
        if username is not None:
            candidate = username.strip()
            if not candidate:
                raise AuthError("用户名不能为空", code="invalid_input", status=400)
            if len(candidate) > 32:
                raise AuthError("用户名最多 32 个字符", code="invalid_input", status=400)
            if candidate.lower() != (user.username or "").lower():
                stored = self._repository.get_password_hash(user_id)
                if not verify_password((current_password or "").strip(), stored):
                    raise AuthError(
                        "修改用户名需要输入当前密码", code="invalid_credentials", status=400
                    )
                existing = self._repository.get_by_username(candidate)
                if existing is not None and existing.user_id != user_id:
                    raise AuthError("用户名已存在", code="username_taken", status=409)
                changed_username = True
                resolved_username = candidate

        resolved_display = None
        if display_name is not None:
            candidate_name = display_name.strip()
            if not candidate_name:
                raise AuthError("昵称不能为空", code="invalid_input", status=400)
            if len(candidate_name) > 32:
                raise AuthError("昵称最多 32 个字符", code="invalid_input", status=400)
            resolved_display = candidate_name

        if changed_username:
            self._repository.update_credentials(user_id, username=resolved_username)
        if resolved_display is not None:
            self._repository.update_profile(user_id, display_name=resolved_display)

        refreshed = self._repository.get_by_id(user_id)
        assert refreshed is not None
        return refreshed

    def set_avatar(self, user_id: str, avatar: str | None) -> UserRecord:
        """只更新头像文件名；文件读写由 ``AvatarService`` 负责。"""
        user = self._repository.get_by_id(user_id)
        if user is None:
            raise AuthError("成员不存在", code="not_found", status=404)
        self._repository.set_avatar(user_id, avatar)
        refreshed = self._repository.get_by_id(user_id)
        assert refreshed is not None
        return refreshed

    def reset_password_by_admin(self, user_id: str, new_password: str) -> None:
        if self._repository.get_by_id(user_id) is None:
            raise AuthError("成员不存在", code="not_found", status=404)
        try:
            self._repository.update_credentials(user_id, password_hash=hash_password(new_password))
        except PasswordError as exc:
            raise AuthError(str(exc), code="weak_password", status=400) from exc
        self._repository.delete_tokens_for_user(user_id)

    # ---------- 邮箱验证码重置 ----------

    async def request_reset(self, account: str) -> ResetRequestOutcome | None:
        """生成验证码并发送；返回掩码后的邮箱与冷却信息。

        账号不存在 / 未绑定邮箱 / 已停用时**不报错**（避免枚举），返回 None。
        冷却期内重复请求不重发，返回剩余等待秒数。
        """
        account = (account or "").strip()
        user = (
            (self._repository.get_by_username(account) or self._repository.get_by_email(account))
            if account
            else None
        )
        if user is None or not user.is_active or not user.email:
            return None

        now = datetime.now(UTC)
        cooldown = max(0, int(self._settings.auth_reset_cooldown_seconds))
        existing = self._repository.get_reset_code(user.user_id)
        if cooldown > 0 and existing is not None and not existing["used_at"]:
            try:
                created_at = datetime.fromisoformat(str(existing["created_at"]))
            except ValueError:
                created_at = None
            if created_at is not None:
                elapsed = (now - created_at).total_seconds()
                if 0 <= elapsed < cooldown:
                    remaining = max(1, ceil(cooldown - elapsed))
                    return ResetRequestOutcome(sent=False, retry_after=remaining)

        if self._email_service is None:
            raise AuthError(
                "邮件服务未配置，无法发送验证码；请联系管理员在设置中填写 SMTP",
                code="email_not_configured",
                status=503,
            )

        code = new_reset_code()
        expires_at = (now + timedelta(minutes=self._settings.reset_code_ttl_minutes)).isoformat()
        self._repository.create_reset_code(
            user_id=user.user_id,
            digest=reset_code_digest(user.user_id, code),
            created_at=now.isoformat(),
            expires_at=expires_at,
        )

        try:
            await self._email_service.send_reset_code(  # type: ignore[attr-defined]
                to=user.email,
                code=code,
                minutes=self._settings.reset_code_ttl_minutes,
            )
        except EmailNotConfiguredError as exc:
            self._repository.delete_reset_code(user.user_id)
            raise AuthError(
                getattr(exc, "message", None) or "邮件服务未配置，无法发送验证码",
                code="email_not_configured",
                status=503,
            ) from exc
        except EmailError as exc:
            self._repository.delete_reset_code(user.user_id)
            raise AuthError(
                getattr(exc, "message", None) or "验证码发送失败，请稍后重试",
                code=str(getattr(exc, "error_type", "email_delivery_failed")),
                status=502,
            ) from exc
        except Exception:
            # 发送失败时清掉验证码，避免留下用户收不到的码占住冷却窗口
            self._repository.delete_reset_code(user.user_id)
            raise
        return ResetRequestOutcome(sent=True, email_hint=_mask_email(user.email))

    def confirm_reset(self, account: str, code: str, new_password: str) -> None:
        user = self._repository.get_by_username(account) or self._repository.get_by_email(account)
        if user is None:
            raise AuthError("验证码无效或已过期", code="invalid_code", status=400)

        record = self._repository.get_reset_code(user.user_id)
        if record is None or record["used_at"]:
            raise AuthError("验证码无效或已过期，请重新获取", code="invalid_code", status=400)

        if int(record["attempts"]) >= self._settings.reset_code_max_attempts:
            raise AuthError("错误次数过多，请重新获取验证码", code="too_many_attempts", status=429)

        try:
            expired = datetime.fromisoformat(str(record["expires_at"])) <= datetime.now(UTC)
        except ValueError:
            expired = True
        if expired:
            raise AuthError("验证码已过期，请重新获取", code="code_expired", status=400)

        if reset_code_digest(user.user_id, (code or "").strip()) != record["code_hash"]:
            self._repository.bump_reset_attempts(user.user_id)
            raise AuthError("验证码不正确", code="invalid_code", status=400)

        try:
            self._repository.update_credentials(
                user.user_id, password_hash=hash_password(new_password)
            )
        except PasswordError as exc:
            raise AuthError(str(exc), code="weak_password", status=400) from exc

        self._repository.consume_reset_code(user.user_id, utc_now())
        self._repository.delete_tokens_for_user(user.user_id)

    # ---------- 成员管理 ----------

    def create_member(
        self,
        *,
        username: str,
        display_name: str,
        email: str | None,
        password: str,
        role: str = ROLE_MEMBER,
    ) -> UserRecord:
        username = _validate_username(username)
        if self._repository.get_by_username(username) is not None:
            raise AuthError("用户名已存在", code="username_taken", status=409)
        normalized_email = _normalize_email(email)
        if normalized_email and self._repository.get_by_email(normalized_email) is not None:
            raise AuthError("邮箱已被占用", code="email_taken", status=409)
        try:
            password_hash = hash_password(password)
        except PasswordError as exc:
            raise AuthError(str(exc), code="weak_password", status=400) from exc
        return self._repository.create(
            username=username,
            display_name=_validate_display_name(display_name, fallback=username),
            email=normalized_email,
            password_hash=password_hash,
            role=role if role in (ROLE_ADMIN, ROLE_MEMBER) else ROLE_MEMBER,
            created_at=utc_now(),
        )

    def update_member(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
        role: str | None = None,
        status: str | None = None,
    ) -> UserRecord:
        user = self._repository.get_by_id(user_id)
        if user is None:
            raise AuthError("成员不存在", code="not_found", status=404)

        if role == ROLE_MEMBER and user.is_admin:
            if self._repository.count_admins() <= 1:
                raise AuthError("至少保留一名管理员", code="last_admin", status=400)
        if status == STATUS_DISABLED and user.is_admin:
            if self._repository.count_admins() <= 1:
                raise AuthError("至少保留一名管理员", code="last_admin", status=400)

        self._repository.update_profile(user_id, display_name=display_name, email=email)
        if role in (ROLE_ADMIN, ROLE_MEMBER) and role != user.role:
            self._repository.set_role(user_id, role)
        if status in (STATUS_ACTIVE, STATUS_DISABLED) and status != user.status:
            self._repository.set_status(user_id, status)
            if status == STATUS_DISABLED:
                self._repository.delete_tokens_for_user(user_id)

        refreshed = self._repository.get_by_id(user_id)
        assert refreshed is not None
        return refreshed


def _validate_username(username: str) -> str:
    candidate = (username or "").strip()
    if not candidate:
        raise AuthError("用户名不能为空", code="invalid_input", status=400)
    if len(candidate) > 32:
        raise AuthError("用户名最多 32 个字符", code="invalid_input", status=400)
    if any(char.isspace() for char in candidate):
        raise AuthError("用户名不能包含空格", code="invalid_input", status=400)
    return candidate


def _validate_display_name(display_name: str, *, fallback: str) -> str:
    candidate = (display_name or "").strip() or fallback
    if len(candidate) > 32:
        raise AuthError("昵称最多 32 个字符", code="invalid_input", status=400)
    return candidate


def _normalize_email(email: str | None) -> str | None:
    candidate = (email or "").strip()
    if not candidate:
        return None
    if not _EMAIL_RE.fullmatch(candidate):
        raise AuthError("邮箱格式不正确", code="invalid_email", status=400)
    return candidate


def _mask_email(value: str) -> str:
    name, _, domain = value.partition("@")
    if not domain:
        return value[:2] + "***"
    visible = name[:2] if len(name) > 2 else name[:1]
    return f"{visible}***@{domain}"
