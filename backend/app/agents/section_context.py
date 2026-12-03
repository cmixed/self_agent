"""按章节相关性选择检索资料，减少 Writer 每章重复注入的上下文。

设计边界：
- 不改引用编号：返回值是 ``dedupe_documents`` 全集的子序列，编号沿用全集位置
  （见 ``format_context_subset``）。Validator 与最终来源列表仍按全集编号。
- 确定性、无模型调用：章节标题 + 要点与文档「文件名 + 正文」做词面重合打分，
  可测试、可复现，不为裁剪额外花钱。
- 安全兜底：匹配不到时返回全集，绝不因裁剪让某章失去资料依据。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.models.state import RetrievedDocument
from app.rag.tools import dedupe_documents

# 每章最多可见的文档条数：5 条 top_k 时减到 3 条，保留 2 条余量避免漏证据。
DEFAULT_MAX_DOCS_PER_SECTION = 3


def _terms(text: str) -> set[str]:
    """提取用于打词的词元：中文按 2-gram，英文 / 数字按整词。"""
    tokens: set[str] = set()
    buffer: list[str] = []
    for char in text:
        if char.isalnum():
            buffer.append(char.lower())
        else:
            _flush(buffer, tokens)
    _flush(buffer, tokens)
    return tokens


def _flush(buffer: list[str], tokens: set[str]) -> None:
    if not buffer:
        return
    word = "".join(buffer)
    if len(word) == 1:
        tokens.add(word)
    else:
        tokens.update(word[i : i + 2] for i in range(len(word) - 1))
    buffer.clear()


def select_documents_for_section(
    documents: Sequence[RetrievedDocument],
    *,
    title: str,
    points: Sequence[str] | None = None,
    max_docs: int = DEFAULT_MAX_DOCS_PER_SECTION,
    max_chars_per_document: int = 800,
) -> list[RetrievedDocument]:
    """选出与本章最相关的检索资料子集（去重全集的子序列）。

    打分取章节标题与要点词元在文档中的覆盖率；同分按原始检索顺序（高分在前）
    稳定排序。无命中时返回**全集**——宁可多给，不让章节缺资料。
    """
    unique = dedupe_documents(documents)
    if max_docs <= 0 or len(unique) <= max_docs:
        return list(unique)

    query_terms = _terms(title) | set().union(*(_terms(p) for p in (points or [])))
    if not query_terms:
        return list(unique)

    scored: list[tuple[float, int, RetrievedDocument]] = []
    for index, document in enumerate(unique):
        content = document.get("content", "")[:max_chars_per_document]
        haystack = f"{document.get('filename', '')}\n{content}"
        doc_terms = _terms(haystack)
        overlap = len(query_terms & doc_terms) / len(query_terms)
        scored.append((overlap, index, document))

    scored.sort(key=lambda item: (-item[0], item[1]))
    selected = [doc for score, _, doc in scored[:max_docs] if score > 0]
    return selected if selected else list(unique)


__all__ = ["DEFAULT_MAX_DOCS_PER_SECTION", "select_documents_for_section"]
