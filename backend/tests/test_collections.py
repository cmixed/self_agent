"""资料集仓储测试：CRUD、库映射幂等、删除只清映射。"""

from __future__ import annotations

from pathlib import Path

from app.memory.collections import CollectionRepository
from app.memory.knowledge import KnowledgeRepository
from app.memory.sqlite import SqliteDatabase


def _db(tmp_path: Path) -> SqliteDatabase:
    database = SqliteDatabase(tmp_path / "collections.db")
    database.initialize()
    return database


def _kb(repo: KnowledgeRepository, name: str) -> str:
    record = repo.create(
        name=name,
        description="",
        owner_id="u-1",
        kind="personal",
        created_at="2026-01-01T00:00:00+00:00",
    )
    return record.kb_id


def test_collection_crud(tmp_path: Path) -> None:
    repo = CollectionRepository(_db(tmp_path))
    created = repo.create(
        name="项目资料", description="论文与代码", owner_id="u-1", created_at="t1"
    )

    assert created.name == "项目资料"
    assert repo.get(created.collection_id) == created
    assert repo.get_by_name("项目资料") == created
    assert [item.name for item in repo.list_all()] == ["项目资料"]

    updated = repo.update(
        created.collection_id, name="新名称", description="新说明", updated_at="t2"
    )
    assert updated is not None
    assert updated.name == "新名称"
    assert updated.description == "新说明"

    assert repo.delete(created.collection_id) == 1
    assert repo.get(created.collection_id) is None


def test_kb_mapping_is_idempotent_and_scoped(tmp_path: Path) -> None:
    database = _db(tmp_path)
    collections = CollectionRepository(database)
    knowledge = KnowledgeRepository(database)
    kb_a = _kb(knowledge, "A")
    kb_b = _kb(knowledge, "B")
    collection = collections.create(name="集", description="", owner_id="u-1", created_at="t1")
    cid = collection.collection_id

    assert collections.add_kb(cid, kb_a, added_at="t1") is True
    assert collections.add_kb(cid, kb_a, added_at="t2") is False
    assert collections.list_kb_ids(cid) == [kb_a]
    assert collections.count_kbs(cid) == 1
    assert collections.list_collection_ids_for_kb(kb_a) == [cid]

    collections.add_kb(cid, kb_b, added_at="t3")
    assert collections.list_kb_ids(cid) == [kb_a, kb_b]
    assert collections.remove_kb(cid, kb_a) == 1
    assert collections.list_kb_ids(cid) == [kb_b]


def test_delete_collection_clears_mapping_but_keeps_kb(tmp_path: Path) -> None:
    database = _db(tmp_path)
    collections = CollectionRepository(database)
    knowledge = KnowledgeRepository(database)
    kb = _kb(knowledge, "留存库")
    collection = collections.create(name="临时集", description="", owner_id="u-1", created_at="t1")
    collections.add_kb(collection.collection_id, kb, added_at="t1")

    collections.delete(collection.collection_id)

    assert collections.list_collection_ids_for_kb(kb) == []
    assert any(item.kb_id == kb for item in knowledge.list_all())
