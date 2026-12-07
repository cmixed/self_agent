"""资料集仓储：知识库的聚合容器与批量授权入口。

表结构见 ``app/memory/sqlite.py``：``collections`` / ``collection_kbs``。
资料集**不参与权限结算**——它只是把若干知识库组织起来，让一次授权能展开成
多条普通 ``kb_shares``（组合优于继承，见 AGENTS.md §4.1 / §11）。
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass

from app.memory.sqlite import SqliteDatabase


@dataclass(frozen=True)
class CollectionRecord:
    collection_id: str
    name: str
    description: str
    owner_id: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class CollectionKbRecord:
    collection_id: str
    kb_id: str
    added_at: str


def _row_to_collection(row: sqlite3.Row | None) -> CollectionRecord | None:
    if row is None:
        return None
    return CollectionRecord(
        collection_id=str(row["collection_id"]),
        name=str(row["name"]),
        description=str(row["description"]),
        owner_id=str(row["owner_id"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class CollectionRepository:
    """资料集与「库 ↔ 集」映射的 SQL 层，不含业务判断。"""

    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def get(self, collection_id: str) -> CollectionRecord | None:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT * FROM collections WHERE collection_id = ?", (collection_id,)
            ).fetchone()
        return _row_to_collection(row)

    def get_by_name(self, name: str) -> CollectionRecord | None:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT * FROM collections WHERE lower(name) = lower(?)", (name.strip(),)
            ).fetchone()
        return _row_to_collection(row)

    def list_all(self) -> list[CollectionRecord]:
        with self._db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM collections ORDER BY created_at ASC"
            ).fetchall()
        return [item for row in rows if (item := _row_to_collection(row)) is not None]

    def create(
        self, *, name: str, description: str, owner_id: str, created_at: str
    ) -> CollectionRecord:
        collection_id = f"col-{uuid.uuid4().hex[:12]}"
        with self._db.connect() as connection:
            connection.execute(
                "INSERT INTO collections "
                "(collection_id, name, description, owner_id, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    collection_id,
                    name.strip(),
                    description.strip(),
                    owner_id,
                    created_at,
                    created_at,
                ),
            )
            connection.commit()
        record = self.get(collection_id)
        assert record is not None
        return record

    def update(
        self, collection_id: str, *, name: str | None, description: str | None, updated_at: str
    ) -> CollectionRecord | None:
        fields: list[str] = []
        params: list[object] = []
        if name is not None:
            fields.append("name = ?")
            params.append(name.strip())
        if description is not None:
            fields.append("description = ?")
            params.append(description.strip())
        if not fields:
            return self.get(collection_id)
        fields.append("updated_at = ?")
        params.append(updated_at)
        params.append(collection_id)
        with self._db.connect() as connection:
            connection.execute(
                f"UPDATE collections SET {', '.join(fields)} WHERE collection_id = ?", params
            )
            connection.commit()
        return self.get(collection_id)

    def delete(self, collection_id: str) -> int:
        with self._db.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM collections WHERE collection_id = ?", (collection_id,)
            )
            connection.commit()
        return cursor.rowcount

    def add_kb(self, collection_id: str, kb_id: str, *, added_at: str) -> bool:
        """加入一个库；已有映射返回 False（幂等，不覆盖加入时间）。"""
        with self._db.connect() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO collection_kbs (collection_id, kb_id, added_at) "
                "VALUES (?, ?, ?)",
                (collection_id, kb_id, added_at),
            )
            connection.commit()
        return cursor.rowcount > 0

    def remove_kb(self, collection_id: str, kb_id: str) -> int:
        with self._db.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM collection_kbs WHERE collection_id = ? AND kb_id = ?",
                (collection_id, kb_id),
            )
            connection.commit()
        return cursor.rowcount

    def list_kb_ids(self, collection_id: str) -> list[str]:
        with self._db.connect() as connection:
            rows = connection.execute(
                "SELECT kb_id FROM collection_kbs WHERE collection_id = ? ORDER BY added_at ASC",
                (collection_id,),
            ).fetchall()
        return [str(row["kb_id"]) for row in rows]

    def list_collection_ids_for_kb(self, kb_id: str) -> list[str]:
        with self._db.connect() as connection:
            rows = connection.execute(
                "SELECT collection_id FROM collection_kbs WHERE kb_id = ? ORDER BY added_at ASC",
                (kb_id,),
            ).fetchall()
        return [str(row["collection_id"]) for row in rows]

    def count_kbs(self, collection_id: str) -> int:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM collection_kbs WHERE collection_id = ?",
                (collection_id,),
            ).fetchone()
        return int(row["n"]) if row else 0


__all__ = ["CollectionKbRecord", "CollectionRecord", "CollectionRepository"]
