"""RAG Tool。

Agent 只能通过本工具查询知识库，不得直接操作 ChromaDB（AGENTS.md §4.1 / §11）。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.models.state import RetrievedDocument
from app.rag.retriever import Retriever

_MAX_CONTEXT_CHARS_PER_DOCUMENT = 800


class RagTool:
    """暴露给 Agent 的知识库检索工具。"""

    def __init__(self, retriever: Retriever) -> None:
        self._retriever = retriever

    async def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        document_ids: Sequence[str] | None = None,
    ) -> list[RetrievedDocument]:
        return await self._retriever.retrieve(query, top_k=top_k, document_ids=document_ids)


def dedupe_documents(documents: Sequence[RetrievedDocument]) -> list[RetrievedDocument]:
    """按 ``chunk_id`` 去重，作为 **引用编号的唯一来源**。

    ``format_context``（作家看到的可引用列表）、``render_references``（最终
    「参考来源」）与任务结果里的 ``sources`` 必须共用同一份去重结果，否则
    三者编号会错位，产生「正文引用 [5] 但来源列表只有 4 条」这类悬空引用。
    ``chunk_id`` 为空时不参与去重（保持原有行为）。
    """
    seen: set[str] = set()
    unique: list[RetrievedDocument] = []
    for document in documents:
        chunk_id = document.get("chunk_id", "")
        if chunk_id and chunk_id in seen:
            continue
        if chunk_id:
            seen.add(chunk_id)
        unique.append(document)
    return unique


def source_char_count(
    documents: Sequence[RetrievedDocument],
    *,
    max_chars_per_document: int = _MAX_CONTEXT_CHARS_PER_DOCUMENT,
) -> int:
    """统计 Writer 实际可见的检索资料字数（去重 + 按上下文上限截断）。

    不能用原始 ``content`` 长度：``format_context`` 每个来源只展示前
    ``max_chars_per_document`` 字，原始 chunk 再长也不会进入提示词。
    """
    return sum(
        min(len(document.get("content", "")), max_chars_per_document)
        for document in dedupe_documents(documents)
    )


def format_context(
    documents: Sequence[RetrievedDocument],
    *,
    max_chars_per_document: int = _MAX_CONTEXT_CHARS_PER_DOCUMENT,
) -> str:
    """把检索结果渲染成带 [编号] 的上下文，供 Writer 引用。

    编号与最终结果中的 sources、以及「参考来源」小节一一对应（统一去重）。
    """
    blocks: list[str] = []
    for index, document in enumerate(dedupe_documents(documents), start=1):
        page = document.get("page")
        location = f"，第 {page} 页" if page is not None else ""
        content = document.get("content", "")[:max_chars_per_document]
        blocks.append(f"[{index}] 来源：{document.get('filename', '')}{location}\n{content}")
    return "\n\n".join(blocks)


def format_context_subset(
    documents: Sequence[RetrievedDocument],
    selected: Sequence[RetrievedDocument],
    *,
    max_chars_per_document: int = _MAX_CONTEXT_CHARS_PER_DOCUMENT,
) -> str:
    """按 ``selected`` 子集渲染上下文，但编号沿用 ``documents`` 全集中的位置。

    编号一致性是硬约束：Validator 的越界检查、最终「参考来源」与任务结果
    ``sources`` 都按 ``dedupe_documents(documents)`` 全集编号。因此本函数先用
    全集确定每条的编号，再只输出 ``selected`` 中出现的条目；Writer 看到的
    ``[n]`` 与最终来源列表严格对齐，裁剪不会制造悬空引用。

    ``selected`` 应取自 ``dedupe_documents(documents)``（同一批对象），按对象身份
    匹配编号，因此编号与 ``format_context`` / ``render_references`` 严格一致。
    """
    unique = dedupe_documents(documents)
    positions: dict[int, int] = {id(document): index for index, document in enumerate(unique)}

    blocks: list[str] = []
    for document in selected:
        index = positions.get(id(document))
        if index is None:
            continue
        page = document.get("page")
        location = f"，第 {page} 页" if page is not None else ""
        content = document.get("content", "")[:max_chars_per_document]
        blocks.append(f"[{index + 1}] 来源：{document.get('filename', '')}{location}\n{content}")
    return "\n\n".join(blocks)


def render_references(documents: Sequence[RetrievedDocument], *, heading: bool = True) -> str:
    """渲染「参考来源」列表。

    编号规则与 :func:`format_context` 及任务结果中的 ``sources`` 保持一致
    （统一走 :func:`dedupe_documents`）。

    ``heading=False`` 用于简洁回答：保留来源列表，但不额外生成一个 Markdown 标题。
    """
    lines: list[str] = []
    for index, document in enumerate(dedupe_documents(documents), start=1):
        page = document.get("page")
        location = f"（第 {page} 页）" if page is not None else ""
        lines.append(f"[{index}] {document.get('filename', '')}{location}")
    if not lines:
        return ""
    prefix = "## 参考来源\n" if heading else "参考来源：\n"
    return prefix + "\n".join(lines)
