"""开放注册、认证能力开关与找回密码（邮箱验证码 + 冷却 + 管理员兜底）。"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import make_settings
from fastapi.testclient import TestClient

from app.auth.service import AuthError, AuthService
from app.main import create_app
from app.memory.sqlite import SqliteDatabase
from app.memory.users import UserRepository
from app.services.email_service import EmailDeliveryError, EmailNotConfiguredError


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _register(client: TestClient, **overrides: str):
    payload = {
        "username": "zhangsan",
        "display_name": "张三",
        "email": "zhangsan@example.com",
        "password": "password123",
        **overrides,
    }
    return client.post("/api/auth/register", json=payload)


def _service(tmp_path: Path, *, email_service: object | None = None, **settings: object):
    database = SqliteDatabase(tmp_path / "auth.db")
    database.initialize()
    repository = UserRepository(database)
    return (
        AuthService(repository, make_settings(**settings), email_service=email_service),
        repository,
    )


class _FakeEmailService:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.sent: list[tuple[str, str, int]] = []

    async def _send(self, to: str, code: str, minutes: int) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append((to, code, minutes))

    async def send_reset_code(self, *, to: str, code: str, minutes: int) -> None:
        await self._send(to, code, minutes)

    async def send_login_code(self, *, to: str, code: str, minutes: int) -> None:
        await self._send(to, code, minutes)

    async def send_bind_email_code(self, *, to: str, code: str, minutes: int) -> None:
        await self._send(to, code, minutes)


# ---------- 注册 ----------


def test_register_creates_active_member_and_returns_token(client: TestClient) -> None:
    response = _register(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["username"] == "zhangsan"
    assert body["user"]["display_name"] == "张三"
    assert body["user"]["email"] == "zhangsan@example.com"
    assert body["user"]["role"] == "member"
    assert body["user"]["status"] == "active"
    assert body["token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "zhangsan"

    # 注册后可用同一口令登录
    login = client.post("/api/auth/login", json={"account": "zhangsan", "password": "password123"})
    assert login.status_code == 200


def test_register_rejects_duplicate_username_and_email(client: TestClient) -> None:
    assert _register(client).status_code == 201

    same_username = _register(client, username="zhangsan", email="other@example.com")
    assert same_username.status_code == 409
    assert "用户名已存在" in same_username.json()["detail"]

    same_email = _register(client, username="lisi", email="zhangsan@example.com")
    assert same_email.status_code == 409
    assert "邮箱已被占用" in same_email.json()["detail"]


def test_register_rejects_weak_password_invalid_email_and_spaces(client: TestClient) -> None:
    weak = _register(client, password="short")
    assert weak.status_code == 400
    assert "至少" in weak.json()["detail"]

    bad_email = _register(client, email="not-an-email")
    assert bad_email.status_code == 400
    assert "邮箱格式" in bad_email.json()["detail"]

    spaced = _register(client, username="zhang san")
    assert spaced.status_code == 400
    assert "空格" in spaced.json()["detail"]


def test_register_can_be_disabled_by_settings(tmp_path: Path) -> None:
    service, repository = _service(tmp_path, auth_allow_registration=False)
    with pytest.raises(AuthError) as exc_info:
        service.register(username="zhangsan", password="password123")
    assert exc_info.value.code == "registration_disabled"
    assert exc_info.value.status == 403
    assert repository.get_by_username("zhangsan") is None


def test_register_email_is_optional(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={"username": "noemail", "password": "password123"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["user"]["email"] is None
    assert response.json()["user"]["display_name"] == "noemail"


def test_auth_config_exposes_switches(client: TestClient) -> None:
    response = client.get("/api/auth/config")
    assert response.status_code == 200
    body = response.json()
    assert body["registration_enabled"] is True
    assert body["password_reset_enabled"] is False  # 测试环境未配置 SMTP
    assert body["email_code_enabled"] is False  # 与 SMTP 配置同源
    assert body["min_password_length"] == 8


# ---------- 找回密码 ----------


def test_reset_request_for_unknown_or_no_email_account_is_generic(client: TestClient) -> None:
    unknown = client.post("/api/auth/reset/request", json={"account": "nobody"})
    assert unknown.status_code == 200
    body = unknown.json()
    assert body["sent"] is False
    assert body["email_hint"] is None
    assert body["retry_after"] == 0
    assert "未绑定邮箱请联系管理员" in body["message"]

    # 注册一个无邮箱账号：同样走通用提示
    _register(client, username="plain", email="")
    plain = client.post("/api/auth/reset/request", json={"account": "plain"})
    assert plain.status_code == 200
    assert plain.json()["sent"] is False
    assert plain.json()["email_hint"] is None


@pytest.mark.asyncio
async def test_reset_flow_sends_code_enforces_cooldown_and_changes_password(tmp_path: Path) -> None:
    email_service = _FakeEmailService()
    service, repository = _service(
        tmp_path,
        email_service=email_service,
        auth_reset_cooldown_seconds=60,
    )
    service.create_member(
        username="alice",
        display_name="Alice",
        email="alice@example.com",
        password="old-password1",
    )

    outcome = await service.request_reset("alice")
    assert outcome is not None and outcome.sent is True
    assert outcome.email_hint == "a***e@example.com"
    assert len(email_service.sent) == 1
    to, code, minutes = email_service.sent[0]
    assert to == "alice@example.com"
    assert len(code) == 6 and minutes == 10

    # 冷却期内不重发，返回剩余秒数
    cooldown = await service.request_reset("ALICE")
    assert cooldown is not None and cooldown.sent is False
    assert cooldown.retry_after > 0
    assert len(email_service.sent) == 1

    service.confirm_reset("alice", code, "new-password1")
    with pytest.raises(AuthError) as exc_info:
        service.login("alice", "old-password1")
    assert exc_info.value.code == "invalid_credentials"
    assert service.login("alice", "new-password1").user.username == "alice"
    assert repository.get_email_code("does-not-exist", "password_reset") is None


@pytest.mark.asyncio
async def test_reset_email_failure_clears_code_and_maps_error(tmp_path: Path) -> None:
    failing = _FakeEmailService(EmailNotConfiguredError("SMTP 未配置"))
    service, repository = _service(tmp_path, email_service=failing)
    member = service.create_member(
        username="bob",
        display_name="Bob",
        email="bob@example.com",
        password="old-password1",
    )

    with pytest.raises(AuthError) as not_configured:
        await service.request_reset("bob")
    assert not_configured.value.code == "email_not_configured"
    assert not_configured.value.status == 503
    assert repository.get_email_code(member.user_id, "password_reset") is None

    delivery = _FakeEmailService(EmailDeliveryError("发信失败"))
    service2, repository2 = _service(tmp_path, email_service=delivery)
    member2 = service2.create_member(
        username="carol",
        display_name="Carol",
        email="carol@example.com",
        password="old-password1",
    )
    with pytest.raises(AuthError) as failed:
        await service2.request_reset("carol")
    assert failed.value.code == "email_delivery_failed"
    assert failed.value.status == 502
    assert repository2.get_email_code(member2.user_id, "password_reset") is None


def test_admin_reset_missing_member_returns_404(client: TestClient) -> None:
    login = client.post("/api/auth/login", json={"account": "admin", "password": "admin12345"})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    response = client.post(
        "/api/members/unotfound0000/password",
        json={"new_password": "new-password1"},
        headers=headers,
    )
    assert response.status_code == 404
