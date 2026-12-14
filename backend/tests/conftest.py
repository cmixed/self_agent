"""pytest 全局配置。

单元测试不依赖真实 DeepSeek API，也不读写仓库内的运行数据：
- 禁用本机 ``.env``；
- ``SQLITE_PATH`` 指向临时目录；
- 每个测试清空进程级缓存（向量集合 / 持久化句柄）。

``smoke`` 标记的测试例外：它们就是要验证真实 API，必须使用本机 ``.env``。
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.api.deps import reset_caches
from app.core.config import Settings, get_settings


def make_settings(**overrides: Any) -> Settings:
    """测试专用 ``Settings``：屏蔽 ``backend/.env``，允许任意字段覆盖。

    刻意做成函数而不是 fixture：多处测试在模块级或 helper 里直接构造，
    fixture 覆盖不到。
    """
    # _env_file 是 pydantic-settings 的运行时参数，.pyi 签名里没有声明；
    # 忽略范围限定在 call-arg，避免掩盖其他类型问题。
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


@pytest.fixture(autouse=True)
def _isolate_settings(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[None]:
    if request.node.get_closest_marker("smoke"):
        yield
        return

    monkeypatch.setattr(
        Settings,
        "model_config",
        {**Settings.model_config, "env_file": None},
    )
    # 运行时 Provider 选择也指向临时目录，避免读写真实 data/settings.json
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    # 测试沿用 X-User-Id 头指定身份（免去为每个用例签发令牌）；
    # 生产默认关闭，见 Settings.allow_header_user。
    monkeypatch.setenv("ALLOW_HEADER_USER", "true")
    # 固定默认成员 id，让 bootstrap 出来的管理员与「不带 X-User-Id 的请求」是同一个人。
    # 值必须符合 uid 规则（字母 + 数字）：带连字符或空值都会让断言漂移。
    monkeypatch.setenv("DEFAULT_USER_ID", "u1testuser")
    # 单元测试默认不自动提取长期记忆：避免任何用例在后台访问真实模型。
    # 需要验证提取的用例在测试体内重新打开并清理 settings 缓存。
    monkeypatch.setenv("MEMORY_AUTO_EXTRACT", "false")
    # 不在测试里加载真实 Embedding 模型：后台预热由生产启动流程负责
    monkeypatch.setenv("EMBEDDING_WARMUP", "false")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("CHECKPOINT_PATH", str(tmp_path / "checkpoints.db"))
    monkeypatch.setenv("SETTINGS_PATH", str(tmp_path / "settings.json"))
    # 技能目录（文件制）：必须隔离，避免读写仓库内真实 data/skills/
    monkeypatch.setenv("SKILLS_DIR", str(tmp_path / "skills"))
    # 成员头像按文件存：同样不能落到仓库内 data/avatars/
    monkeypatch.setenv("AVATARS_DIR", str(tmp_path / "avatars"))

    get_settings.cache_clear()
    reset_caches()
    yield
    get_settings.cache_clear()
    reset_caches()
