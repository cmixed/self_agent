"""检索结果缓存：同 query + 范围 + 文档版本只 embedding 一次。"""

from __future__ import annotations

from pathlib import Path

import pytest
from fakes import FakeEmbeddingProvider

from app.rag.retriever import Retriever
from app.rag.store import ChromaStore
from app.services.document_service import DocumentService


class CountingEmbedding(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__()
        self.query_calls = 0

    async def embed_query(self, text: str) -> list[float]:
        self.query_calls += 1
        return await super().embed_query(text)


def _store(tmp_path: Path) -> ChromaStore:
    return ChromaStore(
        persist_dir=tmp_path / "chroma",
        collection_name="cache_kb",
        embedding_signature=FakeEmbeddingProvider().signature(),
    )


def _service(store: ChromaStore, tmp_path: Path, provider: CountingEmbedding) -> DocumentService:
    return DocumentService(
        provider_factory=lambda: provider,
        store=store,
        documents_dir=tmp_path / "documents",
        chunk_size=200,
        chunk_overlap=20,
    )


async def _setup(
    tmp_path: Path,
) -> tuple[ChromaStore, DocumentService, CountingEmbedding, str, str]:
    store = _store(tmp_path)
    provider = CountingEmbedding()
    service = _service(store, tmp_path, provider)
    first = await service.ingest(
        filename="a.md", content="RAG 使用向量检索增强生成能力，分块影响召回。".encode()
    )
    second = await service.ingest(
        filename="b.md", content="向量数据库负责相似度检索，召回质量取决于切分。".encode()
    )
    return store, service, provider, first.document_id, second.document_id


async def test_same_query_and_scope_hits_cache(tmp_path: Path) -> None:
    store, _, provider, doc_a, _ = await _setup(tmp_path)
    retriever = Retriever(provider, store, top_k=5)

    first = await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    second = await retriever.retrieve("RAG 检索", document_ids=[doc_a])

    assert provider.query_calls == 1
    assert first == second
    assert first


async def test_different_scope_does_not_reuse_cache(tmp_path: Path) -> None:
    store, _, provider, doc_a, doc_b = await _setup(tmp_path)
    retriever = Retriever(provider, store, top_k=5)

    await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    await retriever.retrieve("RAG 检索", document_ids=[doc_b])

    assert provider.query_calls == 2


async def test_document_write_invalidates_cache(tmp_path: Path) -> None:
    store, service, provider, doc_a, _ = await _setup(tmp_path)
    retriever = Retriever(provider, store, top_k=5)

    await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    await service.ingest(filename="c.md", content="新增资料后，旧检索结果必须失效。".encode())
    await retriever.retrieve("RAG 检索", document_ids=[doc_a])

    assert provider.query_calls == 2


async def test_cache_ttl_expires(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, _, provider, doc_a, _ = await _setup(tmp_path)
    retriever = Retriever(provider, store, top_k=5)
    now = 0.0
    monkeypatch.setattr("app.rag.retriever.time.monotonic", lambda: now)

    await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    assert provider.query_calls == 1

    now = 61.0
    await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    assert provider.query_calls == 2


async def test_cache_can_be_disabled(tmp_path: Path) -> None:
    store, _, provider, doc_a, _ = await _setup(tmp_path)
    retriever = Retriever(provider, store, top_k=5)
    retriever.configure_cache(ttl_seconds=0, max_entries=8)

    await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    await retriever.retrieve("RAG 检索", document_ids=[doc_a])

    assert provider.query_calls == 2


async def test_cached_result_is_copied(tmp_path: Path) -> None:
    store, _, provider, doc_a, _ = await _setup(tmp_path)
    retriever = Retriever(provider, store, top_k=5)

    first = await retriever.retrieve("RAG 检索", document_ids=[doc_a])
    first[0]["filename"] = "被调用方修改"
    second = await retriever.retrieve("RAG 检索", document_ids=[doc_a])

    assert second[0]["filename"] != "被调用方修改"
