"""邮箱验证码登录、绑定 / 更换邮箱。

覆盖：验证码登录发码与登录、冷却、未知邮箱统一提示（不枚举）、错误次数与过期、
三种用途的码互不通用、绑定邮箱要验当前密码并往新邮箱发码、确认后身份随新邮箱生效。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import make_settings
from fastapi.testclient import TestClient

from app.auth.service import AuthError, AuthService
from app.main import create_app
from app.memory.sqlite import SqliteDatabase
from app.memory.users import (
    PURPOSE_BIND_EMAIL,
    PURPOSE_EMAIL_LOGIN,
    PURPOSE_PASSWORD_RESET,
    UserRepository,
)

PASSWORD = "old-password1"


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


class _FakeEmailService:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.reset: list[tuple[str, str, int]] = []
        self.login: list[tuple[str, str, int]] = []
        self.bind: list[tuple[str, str, int]] = []

    async def _record(
        self, bucket: list[tuple[str, str, int]], to: str, code: str, minutes: int
    ) -> None:
        if self.error is not None:
            raise self.error
        bucket.append((to, code, minutes))

    async def send_reset_code(self, *, to: str, code: str, minutes: int) -> None:
        await self._record(self.reset, to, code, minutes)

    async def send_login_code(self, *, to: str, code: str, minutes: int) -> None:
        await self._record(self.login, to, code, minutes)

    async def send_bind_email_code(self, *, to: str, code: str, minutes: int) -> None:
        await self._record(self.bind, to, code, minutes)


def _service(
    tmp_path: Path, *, email_service: object | None = None, **settings: object
) -> tuple[AuthService, UserRepository, SqliteDatabase]:
    database = SqliteDatabase(tmp_path / "auth.db")
    database.initialize()
    repository = UserRepository(database)
    service = AuthService(repository, make_settings(**settings), email_service=email_service)
    return service, repository, database


def _member(service: AuthService, username: str = "alice", email: str = "alice@example.com"):
    return service.create_member(
        username=username,
        display_name=username.title(),
        email=email,
        password=PASSWORD,
    )


# ---------- 验证码登录 ----------


@pytest.mark.asyncio
async def test_email_login_sends_code_and_issues_session_token(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, repository, _ = _service(tmp_path, email_service=fake)
    user = _member(service)

    outcome = await service.request_email_login("ALICE@example.com")

    assert outcome is not None and outcome.sent is True
    assert outcome.email_hint == "a***e@example.com"
    assert len(fake.login) == 1
    to, code, minutes = fake.login[0]
    assert (to, len(code), minutes) == ("alice@example.com", 6, 10)
    assert repository.get_email_code(user.user_id, PURPOSE_EMAIL_LOGIN) is not None

    result = service.confirm_email_login("Alice@Example.com", code)
    assert result.user.user_id == user.user_id
    assert service.resolve_token(result.token) is not None

    # 验证码一次性：同一个码不能第二次登录
    with pytest.raises(AuthError) as reused:
        service.confirm_email_login("alice@example.com", code)
    assert reused.value.code == "invalid_code"

    # 用过之后不再占冷却：可以立刻重新发
    again = await service.request_email_login("alice@example.com")
    assert again is not None and again.sent is True
    assert len(fake.login) == 2


@pytest.mark.asyncio
async def test_reserved_email_hint_masks_only_active_bound_account(tmp_path: Path) -> None:
    service, _, _ = _service(tmp_path, email_service=_FakeEmailService())
    alice = _member(service, "alice", "alice@example.com")
    _member(service, "bob", "bob@example.com")
    service.update_member(alice.user_id, status="disabled")
    service.create_member(username="noemail", display_name="NoEmail", email=None, password=PASSWORD)

    # 用户名 / 邮箱都能查，忽略大小写；只返回掩码，不含完整地址
    assert service.reserved_email_hint("bob") == "b***b@example.com"
    assert service.reserved_email_hint("BOB") == "b***b@example.com"
    assert service.reserved_email_hint("bob@example.com") == "b***b@example.com"
    assert "bob@example.com" not in (service.reserved_email_hint("bob") or "")
    # 停用 / 未绑定 / 不存在 / 空账号统一为 None，不区分原因
    assert service.reserved_email_hint("alice") is None
    assert service.reserved_email_hint("noemail") is None
    assert service.reserved_email_hint("nobody") is None
    assert service.reserved_email_hint("") is None


@pytest.mark.asyncio
async def test_email_login_requires_email_to_match_account_reserved_email(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, _, _ = _service(tmp_path, email_service=fake)
    _member(service, "alice", "alice@example.com")
    _member(service, "bob", "bob@example.com")

    # 用户名与输入的完整邮箱不是同一个账号的预留邮箱：不发码
    assert await service.request_email_login("bob@example.com", account="alice") is None
    assert fake.login == []

    sent = await service.request_email_login("ALICE@example.com", account="Alice")
    assert sent is not None and sent.sent is True
    assert len(fake.login) == 1 and fake.login[0][0] == "alice@example.com"


@pytest.mark.asyncio
async def test_email_login_cooldown_blocks_resend(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, _, _ = _service(tmp_path, email_service=fake, auth_reset_cooldown_seconds=60)
    _member(service)

    assert (await service.request_email_login("alice@example.com")).sent is True  # type: ignore[union-attr]
    cooling = await service.request_email_login("alice@example.com")

    assert cooling is not None and cooling.sent is False
    assert cooling.retry_after > 0
    assert len(fake.login) == 1


@pytest.mark.asyncio
async def test_email_login_unknown_or_disabled_returns_none_without_sending(
    tmp_path: Path,
) -> None:
    fake = _FakeEmailService()
    service, _, _ = _service(tmp_path, email_service=fake)
    user = _member(service)

    assert await service.request_email_login("nobody@example.com") is None
    assert await service.request_email_login("") is None

    service.update_member(user.user_id, status="disabled")
    assert await service.request_email_login("alice@example.com") is None
    assert fake.login == []

    with pytest.raises(AuthError) as disabled:
        service.confirm_email_login("alice@example.com", "123456")
    assert disabled.value.code == "invalid_code"


@pytest.mark.asyncio
async def test_email_login_wrong_code_attempts_limit(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, _, _ = _service(tmp_path, email_service=fake)
    _member(service)
    await service.request_email_login("alice@example.com")
    code = fake.login[0][1]
    wrong = "000000" if code != "000000" else "111111"

    for _ in range(5):
        with pytest.raises(AuthError) as wrong_code:
            service.confirm_email_login("alice@example.com", wrong)
        assert wrong_code.value.code == "invalid_code"
        assert wrong_code.value.message == "验证码不正确"

    with pytest.raises(AuthError) as locked:
        service.confirm_email_login("alice@example.com", code)
    assert locked.value.code == "too_many_attempts"
    assert locked.value.status == 429


@pytest.mark.asyncio
async def test_email_login_expired_code_is_rejected(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, repository, database = _service(tmp_path, email_service=fake)
    user = _member(service)
    await service.request_email_login("alice@example.com")
    code = fake.login[0][1]
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    with sqlite3.connect(database.path) as connection:
        connection.execute(
            "UPDATE auth_email_codes SET expires_at = ? WHERE user_id = ? AND purpose = ?",
            (past, user.user_id, PURPOSE_EMAIL_LOGIN),
        )
        connection.commit()

    with pytest.raises(AuthError) as expired:
        service.confirm_email_login("alice@example.com", code)
    assert expired.value.code == "code_expired"
    assert repository.get_email_code(user.user_id, PURPOSE_EMAIL_LOGIN) is not None


@pytest.mark.asyncio
async def test_codes_are_scoped_to_their_purpose(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, repository, _ = _service(tmp_path, email_service=fake)
    user = _member(service)

    await service.request_email_login("alice@example.com")
    login_code = fake.login[0][1]
    reset_outcome = await service.request_reset("alice")
    assert reset_outcome is not None and reset_outcome.sent is True
    reset_code = fake.reset[0][1]

    # 两种码互不顶掉、互不通用
    assert repository.get_email_code(user.user_id, PURPOSE_EMAIL_LOGIN) is not None
    assert repository.get_email_code(user.user_id, PURPOSE_PASSWORD_RESET) is not None

    with pytest.raises(AuthError) as cross_login:
        service.confirm_email_login("alice@example.com", reset_code)
    assert cross_login.value.code == "invalid_code"

    with pytest.raises(AuthError) as cross_reset:
        service.confirm_reset("alice", login_code, "new-password1")
    assert cross_reset.value.code == "invalid_code"

    # 各自的正确码仍然有效
    assert service.confirm_email_login("alice@example.com", login_code).user.user_id == user.user_id
    service.confirm_reset("alice", reset_code, "new-password1")
    assert service.login("alice", "new-password1").user.user_id == user.user_id


# ---------- 绑定 / 更换邮箱 ----------


@pytest.mark.asyncio
async def test_bind_email_requires_password_and_valid_free_address(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, repository, _ = _service(tmp_path, email_service=fake)
    alice = _member(service, "alice", "alice@example.com")
    _member(service, "bob", "bob@example.com")

    with pytest.raises(AuthError) as bad_password:
        await service.request_bind_email(alice.user_id, "new@example.com", "wrong-password")
    assert bad_password.value.code == "invalid_credentials"
    assert bad_password.value.message == "当前密码不正确"

    with pytest.raises(AuthError) as same:
        await service.request_bind_email(alice.user_id, "ALICE@example.com", PASSWORD)
    assert same.value.code == "same_email"

    with pytest.raises(AuthError) as taken:
        await service.request_bind_email(alice.user_id, "bob@example.com", PASSWORD)
    assert taken.value.code == "email_taken"
    assert taken.value.status == 409

    with pytest.raises(AuthError) as invalid:
        await service.request_bind_email(alice.user_id, "not-an-email", PASSWORD)
    assert invalid.value.code == "invalid_email"

    assert fake.bind == []

    outcome = await service.request_bind_email(alice.user_id, "New.Address@Example.com", PASSWORD)

    assert outcome.sent is True
    assert outcome.email_hint == "Ne***ss@Example.com"
    assert len(fake.bind) == 1
    to, code, minutes = fake.bind[0]
    assert (to, len(code), minutes) == ("New.Address@Example.com", 6, 10)
    record = repository.get_email_code(alice.user_id, PURPOSE_BIND_EMAIL)
    assert record is not None and record["target"] == "new.address@example.com"

    cooling = await service.request_bind_email(alice.user_id, "other@example.com", PASSWORD)
    assert cooling.sent is False and cooling.retry_after > 0
    assert len(fake.bind) == 1


@pytest.mark.asyncio
async def test_confirm_bind_email_updates_address_and_login_identity(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, repository, _ = _service(tmp_path, email_service=fake)
    alice = _member(service, "alice", "alice@example.com")
    await service.request_bind_email(alice.user_id, "new@example.com", PASSWORD)
    code = fake.bind[0][1]

    # 确认时的邮箱必须与发码时一致
    with pytest.raises(AuthError) as mismatch:
        service.confirm_bind_email(alice.user_id, "other@example.com", code)
    assert mismatch.value.code == "invalid_code"
    assert "邮箱不匹配" in mismatch.value.message

    updated = service.confirm_bind_email(alice.user_id, "NEW@example.com", code)

    assert updated.email == "NEW@example.com"
    assert repository.get_by_email("new@example.com") is not None
    assert repository.get_by_email("alice@example.com") is None
    # 已绑定成功后再拿同一个邮箱确认：先被「与当前邮箱相同」挡住
    with pytest.raises(AuthError) as reused:
        service.confirm_bind_email(alice.user_id, "new@example.com", code)
    assert reused.value.code == "same_email"

    # 新邮箱立刻可以用来验证码登录，旧邮箱不再能登录
    await service.request_email_login("new@example.com")
    login_code = fake.login[0][1]
    assert service.confirm_email_login("new@example.com", login_code).user.user_id == alice.user_id
    assert await service.request_email_login("alice@example.com") is None
    # 账号密码登录也认新邮箱
    assert service.login("new@example.com", PASSWORD).user.user_id == alice.user_id


@pytest.mark.asyncio
async def test_bind_email_works_for_account_without_email(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, repository, _ = _service(tmp_path, email_service=fake)
    user = _member(service, "noemail", "")
    assert user.email is None

    outcome = await service.request_bind_email(user.user_id, "first@example.com", PASSWORD)
    assert outcome.sent is True
    updated = service.confirm_bind_email(user.user_id, "first@example.com", fake.bind[0][1])
    assert updated.email == "first@example.com"
    assert repository.get_by_email("first@example.com") is not None


@pytest.mark.asyncio
async def test_bind_email_rechecks_taken_address_after_code_verified(tmp_path: Path) -> None:
    fake = _FakeEmailService()
    service, _, _ = _service(tmp_path, email_service=fake)
    alice = _member(service, "alice", "alice@example.com")
    await service.request_bind_email(alice.user_id, "shared@example.com", PASSWORD)
    code = fake.bind[0][1]
    # 发码之后、确认之前，这个地址被另一位成员先绑了
    _member(service, "bob", "shared@example.com")

    with pytest.raises(AuthError) as taken:
        service.confirm_bind_email(alice.user_id, "shared@example.com", code)
    assert taken.value.code == "email_taken"
    assert taken.value.status == 409


@pytest.mark.asyncio
async def test_bind_email_smtp_failure_clears_code(tmp_path: Path) -> None:
    from app.services.email_service import EmailDeliveryError

    fake = _FakeEmailService(EmailDeliveryError("发信失败"))
    service, repository, _ = _service(tmp_path, email_service=fake)
    alice = _member(service)

    with pytest.raises(AuthError) as failed:
        await service.request_bind_email(alice.user_id, "new@example.com", PASSWORD)
    assert failed.value.code == "email_delivery_failed"
    assert failed.value.status == 502
    assert repository.get_email_code(alice.user_id, PURPOSE_BIND_EMAIL) is None


def test_admin_update_member_checks_email_format_and_uniqueness(tmp_path: Path) -> None:
    service, _, _ = _service(tmp_path)
    alice = _member(service, "alice", "alice@example.com")
    _member(service, "bob", "bob@example.com")

    with pytest.raises(AuthError) as taken:
        service.update_member(alice.user_id, email="bob@example.com")
    assert taken.value.code == "email_taken"

    with pytest.raises(AuthError) as invalid:
        service.update_member(alice.user_id, email="not-an-email")
    assert invalid.value.code == "invalid_email"

    # 清空邮箱仍可用：传空串表示解绑
    cleared = service.update_member(alice.user_id, email="")
    assert cleared.email is None


# ---------- API 层 ----------


def test_api_email_config_and_generic_responses(client: TestClient) -> None:
    config = client.get("/api/auth/config").json()
    assert config["email_code_enabled"] is False  # 测试环境未配置 SMTP

    # 按用户名查预留邮箱线索（公开可读）：不存在 / 未绑定为 null，绑定后返回掩码
    empty_hint = client.post("/api/auth/email-login/hint", json={"account": "carol"})
    assert empty_hint.status_code == 200
    assert empty_hint.json() == {"email_hint": None}
    registered = client.post(
        "/api/auth/register",
        json={"username": "carol", "email": "carol@example.com", "password": "password123"},
    )
    assert registered.status_code == 201, registered.text
    hint = client.post("/api/auth/email-login/hint", json={"account": "carol"})
    assert hint.status_code == 200
    assert hint.json() == {"email_hint": "c***l@example.com"}
    by_email = client.post("/api/auth/email-login/hint", json={"account": "carol@example.com"})
    assert by_email.json() == {"email_hint": "c***l@example.com"}
    missing = client.post("/api/auth/email-login/hint", json={"account": "nobody"})
    assert missing.json() == {"email_hint": None}

    unknown = client.post("/api/auth/email-login/request", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    body = unknown.json()
    assert body["sent"] is False
    assert body["email_hint"] is None
    assert body["message"] == "邮箱与预留邮箱不一致，验证码未发送"

    bad_confirm = client.post(
        "/api/auth/email-login/confirm",
        json={"email": "nobody@example.com", "code": "123456"},
    )
    assert bad_confirm.status_code == 400


def test_api_bind_email_maps_errors(client: TestClient) -> None:
    # 测试环境 ALLOW_HEADER_USER=true：请求自动以管理员身份通过鉴权
    login = client.post("/api/auth/login", json={"account": "admin", "password": "admin12345"})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['token']}"}

    wrong_password = client.post(
        "/api/auth/email/request",
        json={"email": "new@example.com", "current_password": "wrong-password"},
        headers=headers,
    )
    assert wrong_password.status_code == 400
    assert wrong_password.json()["detail"] == "当前密码不正确"

    no_smtp = client.post(
        "/api/auth/email/request",
        json={"email": "new@example.com", "current_password": "admin12345"},
        headers=headers,
    )
    assert no_smtp.status_code == 503
    assert "SMTP" in no_smtp.json()["detail"]

    bad_confirm = client.post(
        "/api/auth/email/confirm",
        json={"email": "new@example.com", "code": "123456"},
        headers=headers,
    )
    assert bad_confirm.status_code == 400
