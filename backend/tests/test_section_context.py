"""按章选资料的回归测试：编号一致、相关性排序、无命中兜底。"""

from __future__ import annotations

from app.agents.section_context import select_documents_for_section
from app.models.state import RetrievedDocument
from app.rag.tools import dedupe_documents, format_context, format_context_subset, render_references


def _doc(chunk_id: str, filename: str, content: str) -> RetrievedDocument:
    return RetrievedDocument(
        document_id=f"d-{chunk_id}",
        filename=filename,
        page=None,
        chunk_id=chunk_id,
        content=content,
        score=0.9,
    )


def test_subset_numbering_matches_full_context() -> None:
    """裁剪后 [n] 编号必须与全集一致，且与最终来源列表对齐。"""
    docs = [
        _doc("c1", "RAG综述.md", "检索增强生成的原理与发展"),
        _doc("c2", "向量库.md", "Chroma 向量检索的实现"),
        _doc("c3", "智能体.md", "LangGraph 工作流编排"),
        _doc("c4", "评测.md", "命中率与召回率评测"),
        _doc("c5", "幻觉.md", "引用幻觉的抑制方法"),
    ]
    visible = docs[:2]
    rendered = format_context_subset(docs, visible)

    assert rendered.startswith("[1] 来源：RAG综述.md")
    assert "[2] 来源：向量库.md" in rendered
    assert "[3]" not in rendered
    full = format_context(docs)
    assert rendered.splitlines()[0] == full.splitlines()[0]
    assert "[3] 智能体.md" in render_references(docs)


def test_selection_prefers_relevant_documents() -> None:
    """章节标题命中文档内容时，该文档进入子集。"""
    docs = [
        _doc("c1", "无关.md", "厨房菜谱与烹饪技巧"),
        _doc("c2", "有关.md", "LangGraph 工作流编排与状态管理"),
        _doc("c3", "弱相关.md", "其他主题的材料"),
        _doc("c4", "有关2.md", "LangGraph 智能体节点设计"),
        _doc("c5", "无关2.md", " gardening plants soil"),
    ]
    selected = select_documents_for_section(
        docs, title="LangGraph 工作流编排", points=["状态管理"], max_docs=3
    )
    names = {d["filename"] for d in selected}

    assert "有关.md" in names
    assert "有关2.md" in names
    assert all(d in dedupe_documents(docs) for d in selected)


def test_selection_falls_back_to_full_when_no_match() -> None:
    """词面完全不命中时返回全集，避免章节失去资料依据。"""
    docs = [
        _doc("c1", "a.md", "无关内容甲"),
        _doc("c2", "b.md", "无关内容乙"),
        _doc("c3", "c.md", "无关内容丙"),
        _doc("c4", "d.md", "无关内容丁"),
    ]
    selected = select_documents_for_section(
        docs, title="量子物理", points=["薛定谔方程"], max_docs=2
    )

    assert selected == dedupe_documents(docs)


def test_selection_dedupes_before_scoring() -> None:
    """重复 chunk 只进入子集一次，编号不与来源列表错位。"""
    dup = _doc("c1", "RAG.md", "检索增强生成技术")
    docs = [
        dup,
        dup,
        _doc("c2", "其他.md", "无关材料"),
        _doc("c3", "RAG2.md", "检索增强"),
        _doc("c4", "x.md", " abc"),
    ]
    selected = select_documents_for_section(docs, title="检索增强", points=[], max_docs=3)

    assert len({d["chunk_id"] for d in selected}) == len(selected)
