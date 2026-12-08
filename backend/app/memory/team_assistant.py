"""团队操作提案仓储：AI 只写计划，人批准后才有执行结果。

提案是**一次性**的：``status`` 从 ``pending`` 流转到终态后不再接受确认，
因此不需要额外的去重表来保证幂等。``plan_json`` 只存操作参数，不存任何
凭据；随机口令一类的东西只出现在成员导入的确认结果里，与本表无关。
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass

from app.memory.sqlite import SqliteDatabase

STATUS_PENDING = "pending"
STATUS_APPLIED = "applied"
STATUS_PARTIAL = "partial"
STATUS_REJECTED = "rejected"
STATUS_EXPIRED = "expired"

TERMINAL_STATUSES = (STATUS_APPLIED, STATUS_PARTIAL, STATUS_REJECTED, STATUS_EXPIRED)


@dataclass(frozen=True)
class ProposalRecord:
    proposal_id: str
    actor_id: str
    instruction: str
    summary: str
    status: str
    plan: list[dict[str, object]]
    result: list[dict[str, object]] | None
    note: str
    decided_by: str | None
    decided_at: str | None
    created_at: str
    expires_at: str

    @property
    def pending(self) -> bool:
        return self.status == STATUS_PENDING


def _load_json(raw: str | None) -> list[dict[str, object]] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(parsed, list):
        return None
    return [item for item in parsed if isinstance(item, dict)]


def _row_to_proposal(row: sqlite3.Row | None) -> ProposalRecord | None:
    if row is None:
        return None
    return ProposalRecord(
        proposal_id=str(row["proposal_id"]),
        actor_id=str(row["actor_id"]),
        instruction=str(row["instruction"] or ""),
        summary=str(row["summary"] or ""),
        status=str(row["status"]),
        plan=_load_json(row["plan_json"]) or [],
        result=_load_json(row["result_json"]),
        note=str(row["note"] or ""),
        decided_by=row["decided_by"],
        decided_at=row["decided_at"],
        created_at=str(row["created_at"]),
        expires_at=str(row["expires_at"]),
    )


def new_proposal_id() -> str:
    return f"prop-{uuid.uuid4().hex[:12]}"


class ProposalRepository:
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    def create(
        self,
        *,
        proposal_id: str,
        actor_id: str,
        instruction: str,
        summary: str,
        plan: list[dict[str, object]],
        created_at: str,
        expires_at: str,
    ) -> ProposalRecord:
        with self._database.connect() as connection:
            connection.execute(
                "INSERT INTO op_proposals (proposal_id, actor_id, instruction, summary, "
                "status, plan_json, result_json, note, decided_by, decided_at, "
                "created_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?, NULL, '', NULL, NULL, ?, ?)",
                (
                    proposal_id,
                    actor_id,
                    instruction,
                    summary,
                    STATUS_PENDING,
                    json.dumps(plan, ensure_ascii=False),
                    created_at,
                    expires_at,
                ),
            )
            connection.commit()
        record = self.get(proposal_id)
        assert record is not None
        return record

    def get(self, proposal_id: str) -> ProposalRecord | None:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM op_proposals WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
        return _row_to_proposal(row)

    def list_for_actor(self, actor_id: str, *, limit: int = 20) -> list[ProposalRecord]:
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM op_proposals WHERE actor_id = ? ORDER BY created_at DESC LIMIT ?",
                (actor_id, limit),
            ).fetchall()
        return [record for record in (_row_to_proposal(row) for row in rows) if record]

    def decide(
        self,
        proposal_id: str,
        *,
        status: str,
        decided_by: str,
        decided_at: str,
        note: str,
        result: list[dict[str, object]] | None = None,
    ) -> bool:
        """只允许从 ``pending`` 流转一次，返回是否抢到了这次状态迁移。"""
        with self._database.connect() as connection:
            cursor = connection.execute(
                "UPDATE op_proposals SET status = ?, decided_by = ?, decided_at = ?, "
                "note = ?, result_json = ? WHERE proposal_id = ? AND status = ?",
                (
                    status,
                    decided_by,
                    decided_at,
                    note,
                    json.dumps(result, ensure_ascii=False) if result is not None else None,
                    proposal_id,
                    STATUS_PENDING,
                ),
            )
            connection.commit()
            return bool(cursor.rowcount)

    def count_pending(self) -> int:
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM op_proposals WHERE status = ?", (STATUS_PENDING,)
            ).fetchone()
        return int(row["n"]) if row else 0


__all__ = [
    "STATUS_APPLIED",
    "STATUS_EXPIRED",
    "STATUS_PARTIAL",
    "STATUS_PENDING",
    "STATUS_REJECTED",
    "TERMINAL_STATUSES",
    "ProposalRecord",
    "ProposalRepository",
    "new_proposal_id",
]
