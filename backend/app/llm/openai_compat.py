"""OpenAI Chat Completions 兼容 Provider 基类。

DeepSeek 与 GLM（智谱）都提供 OpenAI 兼容的 ``/chat/completions`` 接口，
因此重试、超时、限流、错误归类等逻辑只需实现一次；具体 Provider 只声明
``name``（协议标识）与 ``display_name``（面向用户的错误信息前缀）。
所有网络细节收敛在本文件内，业务层只看到 :class:`~app.llm.base.LLMError`
的子类（见 AGENTS.md §4.3 / §10 / §25）。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Sequence

import httpx

from app.core.logging import get_logger
from app.llm.base import (
    ChatMessage,
    LLMConfigError,
    LLMError,
    LLMLocalInferenceError,
    LLMLocalServiceUnavailableError,
    LLMProvider,
    LLMQuotaError,
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMUpstreamError,
)
from app.llm.thinking import thinking_override
from app.llm.usage import parse_usage

logger = get_logger(__name__)

_CHAT_COMPLETIONS_PATH = "/chat/completions"
_MAX_ERROR_BODY_CHARS = 300

# 余额/配额不足的上游标识：智谱 code=1113（"余额不足或无可用资源包"）、
# OpenAI 风格 code=insufficient_quota，以及常见中英文措辞兜底。
_QUOTA_CODES = frozenset({"1113", "insufficient_quota", "quota_exceeded", "insufficient_balance"})
_QUOTA_KEYWORDS = (
    "余额不足",
    "无可用资源包",
    "欠费",
    "配额不足",
    "insufficient quota",
    "exceeded your current quota",
    "insufficient balance",
)


def _rejects_json_mode(response: httpx.Response, field: str) -> bool:
    """该 400 是否因为端点不支持给定的 JSON 模式字段。"""
    return _rejects_field(response, field)


def _rejects_field(response: httpx.Response, field: str) -> bool:
    """该 400 是否明确指向某个不被接受的字段。

    只在错误体明确提到该字段时才回退：否则会把真正的请求错误
    （例如模型名拼错）也当成「参数不支持」，掩盖真实原因。
    """
    try:
        text = response.text or ""
    except Exception:  # pragma: no cover - 读取响应体失败时保守处理
        return False
    return field.lower() in text.lower()


def _is_quota_exhausted(response: httpx.Response) -> bool:
    """判断 429 响应是否表示账户余额/配额不足（而非普通限流）。

    只读取错误体的 code 与 message 字段做匹配，不依赖具体厂商结构；
    解析失败时按普通限流处理（保守：宁可重试，也不误判为余额不足）。
    """
    try:
        data = response.json()
    except ValueError:
        return False
    if not isinstance(data, dict):
        return False

    error = data.get("error")
    if not isinstance(error, dict):
        error = data

    code = str(error.get("code") or "").strip().lower()
    if code in _QUOTA_CODES:
        return True

    message = str(error.get("message") or "").lower()
    return any(keyword in message for keyword in _QUOTA_KEYWORDS)


class OpenAICompatProvider(LLMProvider):
    """基于 httpx 的 OpenAI 兼容异步 Provider。"""

    name = "openai_compat"
    # 面向用户的显示名（错误信息前缀），子类必须覆盖
    display_name = "OpenAI 兼容服务"

    # --- 线路协议（子类覆写这几个属性即可复用本类的重试/超时/错误分类）---
    _chat_path: str = _CHAT_COMPLETIONS_PATH
    _json_mode_field: str = "response_format"
    _json_mode_value: object = {"type": "json_object"}
    # 关闭思考模式时附加到请求体的字段；空字典表示该端点不支持/不需要。
    # 子类（如 GLM）按自家协议覆写，例如 {"thinking": {"type": "disabled"}}。
    _thinking_disabled_payload: dict[str, object] = {}

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        api_key_env: str = "API_KEY",
        requires_api_key: bool = True,
        is_local: bool = False,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        # 本地服务（Ollama 等）不需要密钥：requires_api_key=False 时不发 Authorization
        if requires_api_key and (not api_key or not api_key.strip()):
            raise LLMConfigError(f"{api_key_env} 未配置")

        self._api_key = (api_key or "").strip()
        self._model = model
        # 本地服务的错误提示与默认超时不同，需要业务层能区分
        self.is_local = is_local
        # 部分自定义端点不支持 response_format：探测结果缓存到实例，避免每次多一次往返
        self._json_mode_supported: bool | None = None
        # 流式响应未返回 usage 时只提示一次，避免每章刷日志
        self._stream_usage_missing = False
        self._max_retries = max(0, max_retries)
        self._retry_backoff_seconds = retry_backoff_seconds
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout_seconds,
            transport=transport,
        )

    def _build_payload(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float,
        max_tokens: int | None,
        json_mode: bool,
    ) -> dict[str, object]:
        """构造请求体（OpenAI 兼容格式；子类覆写成其它协议）。"""
        payload: dict[str, object] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        # 已知该端点不支持该 JSON 模式字段时不再携带（首次探测失败后置 False）
        if json_mode and self._json_mode_supported is not False:
            payload[self._json_mode_field] = self._json_mode_value
        # 轻量任务关闭思考：仅当 Provider 声明了关闭字段时才附加；
        # 端点不认识该字段时由 optional_fields 回退逻辑自动去掉。
        if thinking_override() is False and self._thinking_disabled_payload:
            payload.update(self._thinking_disabled_payload)
        return payload

    def _local_unavailable(self, exc: Exception) -> LLMLocalServiceUnavailableError:
        return LLMLocalServiceUnavailableError(f"{self.display_name} 无法连接：{exc}")

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        payload = self._build_payload(
            messages, temperature=temperature, max_tokens=max_tokens, json_mode=json_mode
        )
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

        last_error: Exception | None = None
        attempt = 0
        # 「去掉 response_format 再试一次」不占用重试预算（自定义端点兼容性）
        json_fallback_available = True
        # 某些模型/IP 不接受可选的"开关类"字段（如 Ollama 的 think）：
        # 去掉后重试一次，避免把整个任务卡在一个可选参数上
        optional_fields = ("think", "thinking", "reasoning_effort")
        dropped_optional_fields: set[str] = set()
        while attempt <= self._max_retries:
            try:
                response = await self._client.post(self._chat_path, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                if self.is_local and isinstance(exc, httpx.ConnectTimeout):
                    raise self._local_unavailable(exc) from exc
                last_error = LLMTimeoutError(f"{self.display_name} 请求超时：{exc}")
            except httpx.ConnectError as exc:
                # 本地服务连不上（未启动/端口不对）：重试无意义，直接给出可操作提示
                if self.is_local:
                    raise self._local_unavailable(exc) from exc
                last_error = LLMUpstreamError(f"{self.display_name} 网络异常：{exc}")
            except httpx.HTTPError as exc:
                last_error = LLMUpstreamError(f"{self.display_name} 网络异常：{exc}")
            else:
                if response.status_code == 200:
                    if json_mode:
                        self._json_mode_supported = self._json_mode_field in payload
                    return self._parse_response(response)
                if response.status_code == 400:
                    rejected = next(
                        (
                            field
                            for field in optional_fields
                            if field in payload
                            and field not in dropped_optional_fields
                            and _rejects_field(response, field)
                        ),
                        None,
                    )
                    if rejected is not None:
                        payload.pop(rejected, None)
                        dropped_optional_fields.add(rejected)
                        logger.warning(
                            f"端点不接受 {rejected} 参数，已去掉后重试",
                            extra={
                                "node": self.display_name,
                                "event": "optional_field_fallback",
                            },
                        )
                        continue
                if (
                    response.status_code == 400
                    and json_fallback_available
                    and self._json_mode_field in payload
                    and _rejects_json_mode(response, self._json_mode_field)
                ):
                    # 该端点不支持 response_format：去掉参数后用纯提示词 JSON 模式重试，
                    # 结构化仍由 Schema 校验 + 有限重试兜底（见 LLMProvider.chat_structured）
                    payload.pop(self._json_mode_field, None)
                    json_fallback_available = False
                    self._json_mode_supported = False
                    logger.warning(
                        f"端点不支持 {self._json_mode_field}，已回退为纯提示词 JSON 模式",
                        extra={"node": self.display_name, "event": "json_mode_fallback"},
                    )
                    continue
                if response.status_code == 429:
                    # 429 语义有两类：真限流（可退避重试）与账户余额/配额不足
                    # （重试无意义）。后者必须区分出来，否则前端会一直提示
                    # 「限流，请稍后重试」而用户永远等不到成功。
                    if _is_quota_exhausted(response):
                        raise LLMQuotaError(
                            f"{self.display_name} 账户余额或配额不足，请充值或更换 Provider"
                        )
                    last_error = LLMRateLimitError(f"{self.display_name} 触发限流（429）")
                elif response.status_code >= 500:
                    detail = self._describe_http_error(response)
                    if self.is_local:
                        # 本地 5xx 多为上下文/显存问题：直接抛出，不浪费重试预算
                        logger.warning(
                            "本地模型推理失败",
                            extra={
                                "node": self.display_name,
                                "event": "local_inference_failed",
                                "status": str(response.status_code),
                            },
                        )
                        raise LLMLocalInferenceError(detail)
                    last_error = LLMUpstreamError(
                        f"{self.display_name} 服务异常（{response.status_code}）"
                    )
                else:
                    # 4xx 多为请求/鉴权问题，重试无意义，直接抛出
                    raise LLMUpstreamError(self._describe_http_error(response))

            if attempt < self._max_retries:
                await asyncio.sleep(self._retry_backoff_seconds * (2**attempt))
            attempt += 1

        assert last_error is not None
        raise last_error

    async def chat_stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        on_delta: Callable[[str], None],
        temperature: float = 0.7,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """流式对话；只把正文增量交给 ``on_delta``，思考内容不并入正文。

        端点不支持流式时自动回退到非流式 ``chat``，仍保证完整响应与用量统计。
        """
        # JSON 模式逐 token 推送没有意义，直接走非流式
        if json_mode:
            response = await self.chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=True,
            )
            if response.content:
                on_delta(response.content)
            return response

        payload = self._build_payload(
            messages, temperature=temperature, max_tokens=max_tokens, json_mode=False
        )
        payload["stream"] = True
        # OpenAI / DeepSeek 支持在最后一个 chunk 返回 usage；不支持时回退去掉
        payload["stream_options"] = {"include_usage": True}
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

        last_error: LLMError | None = None
        attempt = 0
        while attempt <= self._max_retries:
            content_parts: list[str] = []
            usage: dict[str, int] = {}
            finish_reason: str | None = None
            model = self._model
            emitted = False
            try:
                async with self._client.stream(
                    "POST", self._chat_path, json=payload, headers=headers
                ) as response:
                    if response.status_code != 200:
                        await response.aread()
                        if (
                            response.status_code == 400
                            and "stream_options" in payload
                            and _rejects_field(response, "stream_options")
                        ):
                            payload.pop("stream_options", None)
                            logger.warning(
                                "端点不支持 stream_options，已去掉后重试",
                                extra={"node": self.display_name, "event": "stream_usage_fallback"},
                            )
                            continue
                        if response.status_code == 400 and _rejects_field(response, "stream"):
                            # 端点不支持流式：回退非流式，仍一次性交付全文
                            fallback = await self.chat(
                                messages,
                                temperature=temperature,
                                max_tokens=max_tokens,
                                json_mode=False,
                            )
                            if fallback.content:
                                on_delta(fallback.content)
                            return fallback
                        raise self._stream_http_error(response)

                    content_type = response.headers.get("content-type", "")
                    if "text/event-stream" not in content_type:
                        # 端点忽略 stream 参数，直接返回 JSON：按非流式解析
                        await response.aread()
                        parsed = self._parse_response(response)
                        if parsed.content:
                            on_delta(parsed.content)
                        return parsed

                    async for line in response.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[len("data:") :].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except ValueError:
                            continue
                        if not isinstance(chunk, dict):
                            continue
                        if chunk.get("model"):
                            model = str(chunk["model"])
                        if chunk.get("usage"):
                            usage = parse_usage(chunk["usage"])
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        choice = choices[0] if isinstance(choices[0], dict) else {}
                        delta = choice.get("delta") or {}
                        text = delta.get("content")
                        if isinstance(text, str) and text:
                            emitted = True
                            content_parts.append(text)
                            on_delta(text)
                        reason = choice.get("finish_reason")
                        if reason:
                            finish_reason = str(reason)
            except LLMError as exc:
                if emitted:
                    raise LLMUpstreamError(f"{self.display_name} 流式输出中断：{exc}") from exc
                last_error = exc
                if isinstance(exc, (LLMLocalInferenceError, LLMQuotaError)):
                    raise
            except httpx.TimeoutException as exc:
                if emitted:
                    raise LLMUpstreamError(f"{self.display_name} 流式输出超时") from exc
                last_error = LLMTimeoutError(f"{self.display_name} 请求超时：{exc}")
            except httpx.ConnectError as exc:
                if self.is_local:
                    raise self._local_unavailable(exc) from exc
                if emitted:
                    raise LLMUpstreamError(f"{self.display_name} 流式输出中断") from exc
                last_error = LLMUpstreamError(f"{self.display_name} 网络异常：{exc}")
            except httpx.HTTPError as exc:
                if emitted:
                    raise LLMUpstreamError(f"{self.display_name} 流式输出中断") from exc
                last_error = LLMUpstreamError(f"{self.display_name} 网络异常：{exc}")
            else:
                if not usage and not self._stream_usage_missing:
                    self._stream_usage_missing = True
                    logger.warning(
                        "流式响应未返回 usage，本次 token 用量可能被低估",
                        extra={"node": self.display_name, "event": "stream_usage_missing"},
                    )
                return LLMResponse(
                    content="".join(content_parts),
                    model=model,
                    usage=usage,
                    finish_reason=finish_reason,
                )

            if attempt < self._max_retries:
                await asyncio.sleep(self._retry_backoff_seconds * (2**attempt))
            attempt += 1

        assert last_error is not None
        raise last_error

    def _stream_http_error(self, response: httpx.Response) -> LLMError:
        if response.status_code == 429:
            if _is_quota_exhausted(response):
                return LLMQuotaError(
                    f"{self.display_name} 账户余额或配额不足，请充值或更换 Provider"
                )
            return LLMRateLimitError(f"{self.display_name} 触发限流（429）")
        if response.status_code >= 500:
            detail = self._describe_http_error(response)
            if self.is_local:
                return LLMLocalInferenceError(detail)
            return LLMUpstreamError(f"{self.display_name} 服务异常（{response.status_code}）")
        return LLMUpstreamError(self._describe_http_error(response))

    def _parse_response(self, response: httpx.Response) -> LLMResponse:
        try:
            data = response.json()
            choice = data["choices"][0]
            content = choice["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMUpstreamError(f"{self.display_name} 返回体结构无法解析") from exc

        usage = data.get("usage") or {}
        finish_reason = choice.get("finish_reason")
        return LLMResponse(
            content=content,
            model=data.get("model") or self._model,
            # 缓存命中可能藏在 prompt_tokens_details 里，统一在 parse_usage 中展平
            usage=parse_usage(usage),
            finish_reason=str(finish_reason) if finish_reason else None,
        )

    def _describe_http_error(self, response: httpx.Response) -> str:
        """构造错误描述，绝不包含 Authorization 头或 API Key。"""
        body = response.text[:_MAX_ERROR_BODY_CHARS] if response.text else ""
        suffix = f"：{body}" if body else ""
        return f"{self.display_name} 请求失败（{response.status_code}）{suffix}"

    async def aclose(self) -> None:
        await self._client.aclose()
