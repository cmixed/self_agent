"""「自动」输出方式的判定逻辑与入口分派测试。

判定器只依赖 LLMProvider 的可替换实现，所以这里全部用脚本化假 Provider，
不触网（AGENTS.md §22）。
"""

from __future__ import annotations

import json

import pytest
from fakes import ScriptedProvider

from app.api.tasks import _resolve_output_mode
from app.llm.base import LLMError
from app.models.schemas import TaskRequest
from app.services.output_mode_service import OutputModeResolver

VERBATIM_JSON = json.dumps(
    {"mode": "verbatim", "reason": "用户要一字不改的原文"}, ensure_ascii=False
)
GENERATE_JSON = json.dumps({"mode": "generate", "reason": "用户要一篇综述"}, ensure_ascii=False)


class BrokenProvider(ScriptedProvider):
    """结构化调用必失败的 Provider（模拟模型不可用 / 返回坏 JSON）。"""

    async def chat(self, messages, **kwargs):
        raise LLMError("模型不可用")


@pytest.fixture()
def resolver() -> OutputModeResolver:
    return OutputModeResolver(ScriptedProvider([VERBATIM_JSON]))


@pytest.mark.asyncio
async def test_模型判成原文(resolver: OutputModeResolver) -> None:
    decision = await resolver.decide("把《RAG 综述》那份文档一字不改给我")
    assert decision.mode == "verbatim"
    assert decision.source == "llm"
    assert decision.reason


@pytest.mark.asyncio
async def test_模型判成生成() -> None:
    resolver = OutputModeResolver(ScriptedProvider([GENERATE_JSON]))
    decision = await resolver.decide("根据我的资料写一篇 RAG 综述")
    assert decision.mode == "generate"
    assert decision.source == "llm"


@pytest.mark.asyncio
async def test_不检索时直接判生成且不调用模型() -> None:
    provider = ScriptedProvider([VERBATIM_JSON])
    decision = await OutputModeResolver(provider).decide("把原文给我", retrieval_mode="none")
    assert decision.mode == "generate"
    assert decision.source == "guard"
    # 守卫优先：这种请求根本没法输出原文，不该花一次调用去问
    assert provider.calls == []


@pytest.mark.asyncio
async def test_范围内没有文档时判生成() -> None:
    provider = ScriptedProvider([VERBATIM_JSON])
    decision = await OutputModeResolver(provider).decide("把原文给我", has_documents=False)
    assert decision.mode == "generate"
    assert decision.source == "guard"
    assert provider.calls == []


@pytest.mark.asyncio
async def test_未配置模型时回退生成() -> None:
    decision = await OutputModeResolver(None).decide("把原文给我")
    assert decision.mode == "generate"
    assert decision.source == "guard"


@pytest.mark.asyncio
async def test_模型失败时回退生成不抛错() -> None:
    decision = await OutputModeResolver(BrokenProvider()).decide("把原文给我")
    assert decision.mode == "generate"
    assert decision.source == "fallback"


@pytest.mark.asyncio
async def test_模型返回非法枚举时回退生成() -> None:
    bad = json.dumps({"mode": "rewrite", "reason": "?"})
    decision = await OutputModeResolver(ScriptedProvider([bad, bad, bad])).decide("随便写点")
    assert decision.mode == "generate"
    assert decision.source == "fallback"


# --- 入口分派：auto 必须真正换路径，并把判定过程写进 profile ------------------


@pytest.mark.asyncio
async def test_非自动档原样返回且不带回显字段() -> None:
    mode, extra = await _resolve_output_mode(
        TaskRequest(query="把原文给我", output_mode="verbatim"),
        OutputModeResolver(ScriptedProvider([GENERATE_JSON])),
        retrieval_mode="all",
        retrieval_scope=None,
        visible_ids={"doc-1"},
    )
    assert mode == "verbatim"
    assert extra == {}


@pytest.mark.asyncio
async def test_自动判成生成时带回显字段() -> None:
    resolver = OutputModeResolver(ScriptedProvider([GENERATE_JSON]))
    mode, extra = await _resolve_output_mode(
        TaskRequest(query="根据资料写一篇综述", output_mode="auto"),
        resolver,
        retrieval_mode="all",
        retrieval_scope=None,
        visible_ids={"doc-1"},
    )
    assert mode == "generate"
    assert extra["output_mode_requested"] == "auto"
    assert extra["output_mode"] == "generate"
    assert extra["output_mode_source"] == "llm"
    assert extra["output_mode_reason"]


@pytest.mark.asyncio
async def test_自动判成原文时走原文路径() -> None:
    resolver = OutputModeResolver(ScriptedProvider([VERBATIM_JSON]))
    mode, extra = await _resolve_output_mode(
        TaskRequest(query="把 rag.md 一字不改给我", output_mode="auto"),
        resolver,
        retrieval_mode="all",
        retrieval_scope=None,
        visible_ids={"doc-1"},
    )
    assert mode == "verbatim"
    assert extra["output_mode_requested"] == "auto"


def test_自动判成原文的任务记录里能看见判定理由() -> None:
    """整链路：auto → 模型判原文 → 走确定性原文路径 → profile 带出处。"""
    from fastapi.testclient import TestClient
    from test_verbatim import ORIGINAL_TEXT, _direct_app

    from app.api.deps import get_output_mode_resolver

    app = _direct_app()
    app.dependency_overrides[get_output_mode_resolver] = lambda: OutputModeResolver(
        ScriptedProvider([VERBATIM_JSON])
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/tasks",
            json={"query": "把 rag.md 一字不改给我", "output_mode": "auto"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["output_mode"] == "verbatim"
    assert ORIGINAL_TEXT in body["final_answer"]
    # 落库的是判定结果，「自动」只作为请求方式留痕
    assert body["profile"]["output_mode_requested"] == "auto"
    assert body["profile"]["output_mode_reason"]
    assert body["profile"]["output_mode_source"] == "llm"
