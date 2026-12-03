"""检索器。

Agent 不直接使用本类，而是通过 ``rag/tools.py`` 暴露的 RAG Tool（§4.1 / §11）。
检索结果必须保留 source metadata，便于最终答案引用来源。
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Sequence
from typing import cast

from app.embedding.base import EmbeddingProvider
from app.models.state import RetrievedDocument
from app.rag.store import ChromaStore


class Retriever:
    """基于向量相似度的知识库检索器。"""

    def __init__(self, provider: EmbeddingProvider, store: ChromaStore, *, top_k: int = 5):
        self._provider = provider
        self._store = store
        self._top_k = max(1, top_k)
        self._cache_ttl = 60.0
        self._cache_max = 64
        self._cache: OrderedDict[tuple[object, ...], tuple[float, list[RetrievedDocument]]] = (
            OrderedDict()
        )

    def configure_cache(self, *, ttl_seconds: float, max_entries: int) -> None:
        """由工厂注入缓存参数；TTL <= 0 时关闭缓存。"""
        self._cache_ttl = max(0.0, ttl_seconds)
        self._cache_max = max(1, max_entries)
        self._cache.clear()

    def _cache_key(
        self,
        query: str,
        top_k: int,
        document_ids: Sequence[str] | None,
    ) -> tuple[object, ...]:
        signature = tuple(sorted(self._provider.signature().items()))
        scope = tuple(document_ids) if document_ids is not None else None
        # 包含 store 版本：文档新增 / 删除 / 元数据更新后旧结果立即失效
        return (query, top_k, scope, self._store.version, signature)

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        document_ids: Sequence[str] | None = None,
    ) -> list[RetrievedDocument]:
        """检索；``document_ids`` 非 None 时限定在这些文档内（空列表 → 无结果）。"""
        if not query.strip():
            return []

        target_top_k = top_k or self._top_k
        cache_key = self._cache_key(query, target_top_k, document_ids)
        if self._cache_ttl > 0:
            cached = self._cache.get(cache_key)
            if cached is not None and time.monotonic() - cached[0] < self._cache_ttl:
                self._cache.move_to_end(cache_key)
                return cast(list[RetrievedDocument], [dict(item) for item in cached[1]])

        embedding = await self._provider.embed_query(query)
        hits = await self._store.aquery(
            embedding=embedding, top_k=target_top_k, document_ids=document_ids
        )

        documents: list[RetrievedDocument] = []
        for hit in hits:
            metadata = hit.metadata
            # Chroma cosine distance = 1 - 余弦相似度，转换为相似度分数
            score = round(1.0 - hit.distance, 4) if hit.distance is not None else None
            documents.append(
                RetrievedDocument(
                    document_id=str(metadata.get("document_id", "")),
                    filename=str(metadata.get("filename", "")),
                    page=metadata.get("page") if isinstance(metadata.get("page"), int) else None,
                    chunk_id=str(metadata.get("chunk_id", "")),
                    content=hit.content,
                    score=score,
                )
            )

        if self._cache_ttl > 0:
            self._cache[cache_key] = (time.monotonic(), documents)
            self._cache.move_to_end(cache_key)
            while len(self._cache) > self._cache_max:
                self._cache.popitem(last=False)
        return cast(list[RetrievedDocument], [dict(item) for item in documents])
