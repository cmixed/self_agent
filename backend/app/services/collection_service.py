"""资料集管理：库的聚合容器 + 批量授权入口 + 成员权限矩阵。

资料集**不继承也不覆盖权限**：对集合授权会展开成组内每个知识库的一条普通
共享记录（沿用审批流与能力并集），撤销仍走 ``revoke_share``。这样权限判定的
唯一入口始终是 :mod:`app.services.access`，新增集合不改变结算语义。
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.memory.collections import CollectionRecord, CollectionRepository
from app.memory.knowledge import KnowledgeRepository
from app.memory.users import UserRecord, UserRepository
from app.services.access import AccessService, Caps
from app.services.document_service import DocumentService
from app.services.knowledge_service import KnowledgeError, KnowledgeService


class CollectionError(Exception):
    def __init__(self, message: str, *, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def _now() -> str:
    return datetime.now(UTC).isoformat()


class CollectionService:
    def __init__(
        self,
        collections: CollectionRepository,
        knowledge: KnowledgeRepository,
        users: UserRepository,
        access: AccessService,
        knowledge_service: KnowledgeService,
        documents: DocumentService,
    ) -> None:
        self._collections = collections
        self._knowledge = knowledge
        self._users = users
        self._access = access
        self._knowledge_service = knowledge_service
        self._documents = documents

    # --- 资料集 CRUD ---

    def list_collections(self, user: UserRecord) -> list[dict[str, object]]:
        """所有成员可见集合（用于选择授权目标）；can_manage 决定能否改成员。"""
        rows: list[dict[str, object]] = []
        for collection in self._collections.list_all():
            kb_ids = self._collections.list_kb_ids(collection.collection_id)
            rows.append(
                {
                    "collection_id": collection.collection_id,
                    "name": collection.name,
                    "description": collection.description,
                    "owner_id": collection.owner_id,
                    "owner_name": self._owner_name(collection.owner_id),
                    "kb_ids": kb_ids,
                    "kb_count": len(kb_ids),
                    "can_manage": self.can_manage(collection, user),
                    "created_at": collection.created_at,
                    "updated_at": collection.updated_at,
                }
            )
        return rows

    def _owner_name(self, owner_id: str) -> str:
        owner = self._users.get_by_id(owner_id)
        return (owner.display_name if owner else "") or owner_id

    def can_manage(self, collection: CollectionRecord, user: UserRecord) -> bool:
        return user.is_admin or collection.owner_id == user.user_id

    def get(self, collection_id: str) -> CollectionRecord:
        record = self._collections.get(collection_id)
        if record is None:
            raise CollectionError("资料集不存在", status=404)
        return record

    def create(self, *, name: str, description: str, user: UserRecord) -> CollectionRecord:
        if not name.strip():
            raise CollectionError("名称不能为空", status=422)
        if self._collections.get_by_name(name) is not None:
            raise CollectionError("同名资料集已存在", status=409)
        return self._collections.create(
            name=name, description=description, owner_id=user.user_id, created_at=_now()
        )

    def update(
        self,
        collection_id: str,
        *,
        name: str | None,
        description: str | None,
        user: UserRecord,
    ) -> CollectionRecord:
        record = self.get(collection_id)
        if not self.can_manage(record, user):
            raise CollectionError("只有创建者或管理员可以修改资料集", status=403)
        if name is not None:
            duplicate = self._collections.get_by_name(name)
            if duplicate is not None and duplicate.collection_id != collection_id:
                raise CollectionError("同名资料集已存在", status=409)
        updated = self._collections.update(
            collection_id, name=name, description=description, updated_at=_now()
        )
        assert updated is not None
        return updated

    def delete(self, collection_id: str, *, user: UserRecord) -> None:
        record = self.get(collection_id)
        if not self.can_manage(record, user):
            raise CollectionError("只有创建者或管理员可以删除资料集", status=403)
        self._collections.delete(collection_id)

    # --- 库 ↔ 集映射 ---

    def add_kb(self, collection_id: str, kb_id: str, *, user: UserRecord) -> None:
        record = self.get(collection_id)
        if not self.can_manage(record, user):
            raise CollectionError("只有创建者或管理员可以管理资料集成员", status=403)
        try:
            self._knowledge_service.get_kb(kb_id)
        except KnowledgeError as exc:
            raise CollectionError("知识库不存在", status=404) from exc
        self._collections.add_kb(collection_id, kb_id, added_at=_now())

    def remove_kb(self, collection_id: str, kb_id: str, *, user: UserRecord) -> None:
        record = self.get(collection_id)
        if not self.can_manage(record, user):
            raise CollectionError("只有创建者或管理员可以管理资料集成员", status=403)
        if self._collections.remove_kb(collection_id, kb_id) == 0:
            raise CollectionError("该库不在此资料集中", status=404)

    # --- 批量授权：展开成多条普通共享 ---

    async def grant(
        self,
        collection_id: str,
        *,
        subject_type: str,
        subject_id: str,
        caps: Caps,
        reason: str,
        user: UserRecord,
    ) -> list[dict[str, object]]:
        """对资料集授权 = 对组内每个库各建一条整库共享，复用同一审批流。"""
        self.get(collection_id)
        kb_ids = self._collections.list_kb_ids(collection_id)
        if not kb_ids:
            raise CollectionError("资料集还没有知识库", status=422)

        results: list[dict[str, object]] = []
        for kb_id in kb_ids:
            try:
                share = await self._knowledge_service.create_share(
                    kb_id,
                    subject_type=subject_type,
                    subject_id=subject_id,
                    caps=caps,
                    document_ids=None,
                    reason=reason,
                    user=user,
                )
            except KnowledgeError as exc:
                results.append({"kb_id": kb_id, "error": exc.message, "error_status": exc.status})
                continue
            results.append(
                {
                    "kb_id": kb_id,
                    "share_id": share.share_id,
                    "status": share.status,
                    "caps": Caps.from_share(share).as_dict(),
                }
            )
        return results

    # --- 权限矩阵：某个成员 × 库 × 文档 × 能力 ---

    async def matrix(self, *, subject_id: str, user: UserRecord) -> dict[str, object]:
        """管理员查询指定成员的可见范围；普通成员只能查自己。"""
        if not user.is_admin and user.user_id != subject_id:
            raise CollectionError("只能查看自己的权限", status=403)
        subject = self._users.get_by_id(subject_id)
        if subject is None:
            raise CollectionError("成员不存在", status=404)

        access = self._access.resolve(subject.user_id, is_admin=subject.is_admin)
        rows: list[dict[str, object]] = []
        for kb in self._knowledge.list_all():
            kb_caps = access.kb_caps(kb.kb_id)
            documents = await self._documents.list_documents(
                user_id=subject.user_id, is_admin=subject.is_admin, kb_id=kb.kb_id
            )
            doc_rows: list[dict[str, object]] = []
            for document in documents:
                doc_caps = access.document_caps(kb.kb_id, document.document_id)
                doc_rows.append(
                    {
                        "document_id": document.document_id,
                        "filename": document.filename,
                        "caps": doc_caps.as_dict(),
                        "caps_label": doc_caps.describe(),
                    }
                )
            rows.append(
                {
                    "kb_id": kb.kb_id,
                    "kb_name": kb.name,
                    "caps": kb_caps.as_dict(),
                    "caps_label": kb_caps.describe(),
                    "documents": doc_rows,
                }
            )
        return {
            "subject_id": subject.user_id,
            "subject_name": subject.display_name,
            "items": rows,
        }


__all__ = ["CollectionError", "CollectionService"]
