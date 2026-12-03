"""流式 token 总线。

Agent 节点与 Provider 不直接持有 SSE 队列：Writer 在流式模式下把增量交给
当前任务的 sink，TaskService 统一把它转换成 ``writer_token`` 事件。

没有 sink（同步 ``TaskService.run``、单元测试、非 SSE 调用）时，
``emit_token`` 是 no-op，Provider 也会退回非流式 ``chat``。
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

TokenCallback = Callable[[str], None]
FlushCallback = Callable[[], None]


class TokenSink:
    """当前任务的可写 token 目标；由 TaskService 创建。"""

    def __init__(self, push: TokenCallback, flush: FlushCallback) -> None:
        self.push = push
        self.flush = flush


_sink: ContextVar[TokenSink | None] = ContextVar("llm_token_sink", default=None)


@contextmanager
def capture_tokens(sink: TokenSink) -> Iterator[None]:
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


def current_token_sink() -> TokenSink | None:
    return _sink.get()


def emit_token(text: str) -> None:
    sink = _sink.get()
    if sink is not None and text:
        sink.push(text)


def flush_tokens() -> None:
    sink = _sink.get()
    if sink is not None:
        sink.flush()
