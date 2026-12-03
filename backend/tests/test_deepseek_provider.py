from __future__ import annotations

import httpx
import pytest
from pydantic import BaseModel

from app.llm.base import (
    ChatMessage,
    LLMConfigError,
    LLMRateLimitError,
    LLMResponseFormatError,
    LLMTimeoutError,
    LLMUpstreamError,
)
from app.llm.deepseek import DeepSeekProvider


def make_provider(handler, **kwargs) -> DeepSeekProvider:
    """构造注入了 MockTransport 的 Provider，不产生真实网络请求。"""
    kwargs.setdefault("max_retries", 2)
    return DeepSeekProvider(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        retry_backoff_seconds=0.0,
        **kwargs,
    )


def success_body(content: str = "hi") -> dict:
    return {
        "model": "deepseek-flash",
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
    }


def test_provider_requires_api_key() -> None:
    with pytest.raises(LLMConfigError):
        DeepSeekProvider(api_key="   ")


async def test_chat_success_parses_content_and_usage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-key"
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(200, json=success_body("你好"))

    provider = make_provider(handler)
    try:
        response = await provider.chat([ChatMessage(role="user", content="你好")])
        assert response.content == "你好"
        assert response.model == "deepseek-flash"
        assert response.usage["total_tokens"] == 3
    finally:
        await provider.aclose()


async def test_chat_4xx_does_not_retry() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(401, json={"error": {"message": "invalid key"}})

    provider = make_provider(handler)
    try:
        with pytest.raises(LLMUpstreamError):
            await provider.chat([ChatMessage(role="user", content="hi")])
        assert calls["n"] == 1
    finally:
        await provider.aclose()


async def test_chat_retries_on_429_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"error": "rate limited"})
        return httpx.Response(200, json=success_body("ok"))

    provider = make_provider(handler)
    try:
        response = await provider.chat([ChatMessage(role="user", content="hi")])
        assert response.content == "ok"
        assert calls["n"] == 2
    finally:
        await provider.aclose()


async def test_chat_timeout_is_retried_then_raises_timeout() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("boom")

    provider = make_provider(handler, max_retries=1)
    try:
        with pytest.raises(LLMTimeoutError):
            await provider.chat([ChatMessage(role="user", content="hi")])
        assert calls["n"] == 2
    finally:
        await provider.aclose()


async def test_chat_exhausts_retries_on_rate_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate limited"})

    provider = make_provider(handler, max_retries=1)
    try:
        with pytest.raises(LLMRateLimitError):
            await provider.chat([ChatMessage(role="user", content="hi")])
    finally:
        await provider.aclose()


async def test_chat_error_message_never_leaks_api_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "bad request"}})

    provider = make_provider(handler)
    try:
        with pytest.raises(LLMUpstreamError) as exc_info:
            await provider.chat([ChatMessage(role="user", content="hi")])
        assert "test-key" not in str(exc_info.value)
    finally:
        await provider.aclose()


class _Plan(BaseModel):
    goal: str


async def test_chat_structured_validates_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=success_body('{"goal": "写一篇综述"}'))

    provider = make_provider(handler)
    try:
        plan = await provider.chat_structured([ChatMessage(role="user", content="规划")], _Plan)
        assert plan.goal == "写一篇综述"
    finally:
        await provider.aclose()


async def test_chat_structured_raises_after_limited_retries() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=success_body("这不是 JSON"))

    provider = make_provider(handler)
    try:
        with pytest.raises(LLMResponseFormatError):
            await provider.chat_structured(
                [ChatMessage(role="user", content="规划")], _Plan, max_retries=1
            )
    finally:
        await provider.aclose()


async def test_finish_reason_is_parsed_for_truncation_visibility() -> None:
    """finish_reason=length 必须能透出（否则截断完全不可见）。"""

    def handler(request: httpx.Request) -> httpx.Response:
        body = success_body("被截断的正文")
        body["choices"][0]["finish_reason"] = "length"
        return httpx.Response(200, json=body)

    provider = make_provider(handler)
    try:
        response = await provider.chat([ChatMessage(role="user", content="写一章")])
        assert response.finish_reason == "length"
    finally:
        await provider.aclose()


async def test_finish_reason_none_when_upstream_omits_it() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=success_body("正常结尾"))

    provider = make_provider(handler)
    try:
        response = await provider.chat([ChatMessage(role="user", content="写一章")])
        assert response.finish_reason is None
    finally:
        await provider.aclose()


async def test_chat_stream_parses_deltas_usage_and_ignores_reasoning() -> None:
    import json

    deltas: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert payload["stream_options"] == {"include_usage": True}
        body = "\n".join(
            [
                'data: {"model":"deepseek-flash","choices":[{"delta":{"content":"你"}}]}',
                'data: {"choices":[{"delta":{"reasoning_content":"思考内容"}}]}',
                'data: {"choices":[{"delta":{"content":"好"},"finish_reason":"stop"}]}',
                'data: {"choices":[],"usage":'
                '{"prompt_tokens":1,"completion_tokens":2,"total_tokens":3}}',
                "data: [DONE]",
                "",
            ]
        )
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    provider = make_provider(handler)
    try:
        response = await provider.chat_stream(
            [ChatMessage(role="user", content="写一章")],
            on_delta=deltas.append,
        )
        assert "".join(deltas) == "你好"
        assert response.content == "你好"
        assert response.finish_reason == "stop"
        assert response.usage["total_tokens"] == 3
    finally:
        await provider.aclose()


async def test_chat_stream_removes_unsupported_stream_options() -> None:
    import json

    calls = {"n": 0}
    deltas: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        payload = json.loads(request.content)
        if calls["n"] == 1:
            assert "stream_options" in payload
            return httpx.Response(400, json={"error": "stream_options is not supported"})
        assert "stream_options" not in payload
        body = "\n".join(
            [
                'data: {"choices":[{"delta":{"content":"正文"},"finish_reason":"stop"}]}',
                "data: [DONE]",
                "",
            ]
        )
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    provider = make_provider(handler)
    try:
        response = await provider.chat_stream(
            [ChatMessage(role="user", content="写一章")],
            on_delta=deltas.append,
        )
        assert calls["n"] == 2
        assert response.content == "正文"
        assert "".join(deltas) == "正文"
    finally:
        await provider.aclose()
