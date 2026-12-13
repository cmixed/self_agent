"""个人资料接口：改昵称 / 改登录名 / 头像上传与读取。

全部用 TestClient + 临时头像目录，不依赖真实 data/ 目录（AGENTS.md §22）。
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

# 最小合法 PNG（1×1，透明）与 JPEG 头；只用于验证魔数判定，不要求真能解码
PNG_BYTES = (
    bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
        "890000000a49444154789c6300010000050001"
    )
    + b"\x00" * 32
)
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 64
TEXT_BYTES = b"not an image at all"


@pytest.fixture()
def avatar_dir(tmp_path) -> Path:
    """头像目录由 conftest 统一指向临时目录，这里只把路径交给用例断言文件数。"""
    return tmp_path / "avatars"


def _login(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"account": "admin", "password": "admin12345"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_改昵称不需要密码(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        response = client.patch("/api/profile", json={"display_name": "新昵称"}, headers=headers)
        assert response.status_code == 200
        assert response.json()["display_name"] == "新昵称"
        # 主键不变：识别基准始终是 user_id
        assert response.json()["user_id"] == "local-user"


def test_改登录名必须带当前密码(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        denied = client.patch("/api/profile", json={"username": "newname"}, headers=headers)
        assert denied.status_code == 400
        assert "当前密码" in denied.json()["detail"]

        wrong = client.patch(
            "/api/profile",
            json={"username": "newname", "current_password": "wrong-password"},
            headers=headers,
        )
        assert wrong.status_code == 400

        ok = client.patch(
            "/api/profile",
            json={"username": "newname", "current_password": "admin12345"},
            headers=headers,
        )
        assert ok.status_code == 200
        assert ok.json()["username"] == "newname"


def test_登录名不能与别人重复(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        created = client.post(
            "/api/members",
            json={
                "username": "other",
                "display_name": "别人",
                "password": "password12345",
                "role": "member",
            },
            headers=headers,
        )
        assert created.status_code == 201

        response = client.patch(
            "/api/profile",
            json={"username": "other", "current_password": "admin12345"},
            headers=headers,
        )
        assert response.status_code == 409


def test_上传头像_返回文件名并可取回(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        response = client.post(
            "/api/profile/avatar",
            files={"file": ("me.png", PNG_BYTES, "image/png")},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        name = response.json()["avatar"]
        assert name and name.endswith(".png")

        fetched = client.get("/api/profile/avatar/local-user", headers=headers)
        assert fetched.status_code == 200
        assert fetched.headers["content-type"] == "image/png"
        assert fetched.content == PNG_BYTES


def test_jpeg_也接受(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        response = client.post(
            "/api/profile/avatar",
            files={"file": ("me.jpg", JPEG_BYTES, "image/jpeg")},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["avatar"].endswith(".jpg")


def test_非图片按魔数拒绝(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        # 文件名与 Content-Type 都伪装成 png，只有字节是假的
        response = client.post(
            "/api/profile/avatar",
            files={"file": ("fake.png", TEXT_BYTES, "image/png")},
            headers=headers,
        )
        assert response.status_code == 415


def test_超过_2MB_拒绝(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        big = PNG_BYTES + b"\x00" * (2 * 1024 * 1024)
        response = client.post(
            "/api/profile/avatar",
            files={"file": ("big.png", io.BytesIO(big), "image/png")},
            headers=headers,
        )
        assert response.status_code == 413


def test_换头像会删掉旧文件(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        first = client.post(
            "/api/profile/avatar",
            files={"file": ("a.png", PNG_BYTES, "image/png")},
            headers=headers,
        ).json()["avatar"]
        second = client.post(
            "/api/profile/avatar",
            files={"file": ("b.jpg", JPEG_BYTES, "image/jpeg")},
            headers=headers,
        ).json()["avatar"]

        assert first != second
        files = sorted(p.name for p in avatar_dir.iterdir())
        assert files == [second]


def test_删除头像后读取返回_404(avatar_dir: Path) -> None:
    with TestClient(create_app()) as client:
        headers = _login(client)
        client.post(
            "/api/profile/avatar",
            files={"file": ("a.png", PNG_BYTES, "image/png")},
            headers=headers,
        )
        removed = client.delete("/api/profile/avatar", headers=headers)
        assert removed.status_code == 200
        assert removed.json()["avatar"] is None
        assert client.get("/api/profile/avatar/local-user", headers=headers).status_code == 404


def test_读头像需要登录(avatar_dir: Path, monkeypatch) -> None:
    # 测试环境默认放开 X-User-Id 头（见 conftest），这里显式关掉才能验证真实部署下的 401
    monkeypatch.setenv("ALLOW_HEADER_USER", "false")
    with TestClient(create_app()) as client:
        assert client.get("/api/profile/avatar/local-user").status_code == 401
