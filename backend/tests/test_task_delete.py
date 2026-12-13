"""历史任务批量删除：仓储级联、运行中守卫、接口回显、检查点清理。"""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.deps import build_task_repository, get_checkpoint_store
from app.core.checkpoint import CheckpointStore
from app.main import create_app
from app.memory.repository import MemoryRepository, TaskDeleteOutcome, TaskRepository
from app.memory.sqlite import SqliteDatabase


def _repository(tmp_path: Path) -> tuple[SqliteDatabase, TaskRepository]:
    database = SqliteDatabase(tmp_path / "app.db")
    database.initialize()
    return database, TaskRepository(database)


# --- 仓储层 ---


async def test_delete_finished_task_cascades_runs_and_clears_memory_source(
    tmp_path: Path,
) -> None:
    database, repository = _repository(tmp_path)
    await repository.start_run(task_id="t1", user_id="u1", query="写综述")
    await repository.finish_run(task_id="t1", result={"status": "completed"})
    await MemoryRepository(database).add_memory(
        "u1", kind="preference", content="偏好简洁的表述", source_task_id="t1"
    )

    outcome = await repository.delete_tasks(user_id="u1", task_ids=["t1"])

    assert outcome == TaskDeleteOutcome(deleted=["t1"], running=[], missing=[])
    assert await repository.get_task("t1") is None
    # 运行记录随任务级联删除（task_runs 有 ON DELETE CASCADE）
    assert await repository.list_attempts("t1") == []
    # 记忆本体保留，只断开指向已删任务的来源引用
    with database.connect() as connection:
        rows = connection.execute("SELECT content, source_task_id FROM memories").fetchall()
    assert [(row["content"], row["source_task_id"]) for row in rows] == [("偏好简洁的表述", None)]


async def test_running_task_is_skipped_not_deleted(tmp_path: Path) -> None:
    _, repository = _repository(tmp_path)
    await repository.start_run(task_id="busy", user_id="u1", query="还在跑")

    outcome = await repository.delete_tasks(user_id="u1", task_ids=["busy"])

    assert outcome.deleted == []
    assert outcome.running == ["busy"]
    assert (await repository.get_task("busy")) is not None


async def test_other_users_and_unknown_ids_are_missing(tmp_path: Path) -> None:
    _, repository = _repository(tmp_path)
    await repository.start_run(task_id="theirs", user_id="u2", query="别人的")
    await repository.finish_run(task_id="theirs", result={"status": "completed"})

    outcome = await repository.delete_tasks(user_id="u1", task_ids=["theirs", "ghost"])

    # 别人的任务与不存在的 id 归为一类，不据此泄露「存在但无权」
    assert outcome.deleted == []
    assert outcome.missing == ["theirs", "ghost"]
    assert (await repository.get_task("theirs")) is not None


async def test_duplicate_ids_are_deduped_and_keep_request_order(tmp_path: Path) -> None:
    _, repository = _repository(tmp_path)
    for task_id in ("a", "b"):
        await repository.start_run(task_id=task_id, user_id="u1", query=f"任务 {task_id}")
        await repository.finish_run(task_id=task_id, result={"status": "completed"})

    outcome = await repository.delete_tasks(user_id="u1", task_ids=["b", "a", "b"])

    assert outcome.deleted == ["b", "a"]
    assert await repository.list_tasks(user_id="u1", limit=10) == []


# --- 检查点 ---


async def test_checkpoint_threads_are_purged(tmp_path: Path) -> None:
    path = tmp_path / "checkpoints.db"
    store = CheckpointStore(path)
    await store.start()
    try:
        # 直接按 saver 建出的表写行：只填 NOT NULL 列，验证「按 thread_id 清表」
        with sqlite3.connect(path) as connection:
            connection.execute(
                """INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id)
                   VALUES (?, '', ?)""",
                ("t1", "1"),
            )
            connection.execute(
                """INSERT INTO writes
                       (thread_id, checkpoint_ns, checkpoint_id, task_id, task_path, idx, channel)
                   VALUES (?, '', ?, ?, '', 0, ?)""",
                ("t2", "1", "task", "messages"),
            )
            connection.commit()

        removed = await store.delete_threads(["t1"])

        assert removed == 1
        with sqlite3.connect(path) as connection:
            assert connection.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0] == 0
            # 未请求的 thread 不受影响
            assert connection.execute("SELECT thread_id FROM writes").fetchall() == [("t2",)]
    finally:
        await store.close()


# --- 接口层 ---


class RecordingCheckpoints:
    """记录被清理的线程，避免测试依赖真实的 checkpoint 库。"""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def snapshot(self, thread_id: str) -> dict | None:
        return None

    async def delete_threads(self, thread_ids: object) -> int:
        ids = list(thread_ids) if isinstance(thread_ids, (list, tuple)) else []
        self.calls.append(ids)
        return len(ids)


def test_bulk_delete_reports_deleted_running_and_missing() -> None:
    checkpoints = RecordingCheckpoints()
    app = create_app()
    app.dependency_overrides[get_checkpoint_store] = lambda: checkpoints
    repository = build_task_repository()

    with TestClient(app) as client:
        asyncio.run(repository.start_run(task_id="done", user_id="u1", query="写一篇综述"))
        asyncio.run(repository.finish_run(task_id="done", result={"status": "completed"}))
        asyncio.run(repository.start_run(task_id="busy", user_id="u1", query="还在跑"))
        asyncio.run(repository.start_run(task_id="other", user_id="u2", query="别人的"))
        asyncio.run(repository.finish_run(task_id="other", result={"status": "completed"}))

        response = client.post(
            "/api/tasks/delete",
            json={"task_ids": ["done", "busy", "other", "ghost"]},
            headers={"X-User-Id": "u1"},
        )

        assert response.status_code == 200
        assert response.json() == {
            "deleted": ["done"],
            "running": ["busy"],
            "missing": ["other", "ghost"],
        }
        assert checkpoints.calls == [["done"]]
        assert client.get("/api/tasks/done", headers={"X-User-Id": "u1"}).status_code == 404
        assert client.get("/api/tasks/busy", headers={"X-User-Id": "u1"}).status_code == 200
        listed = client.get("/api/tasks?limit=100", headers={"X-User-Id": "u1"}).json()["tasks"]
        assert [task["task_id"] for task in listed] == ["busy"]


def test_bulk_delete_validates_payload_size() -> None:
    app = create_app()
    app.dependency_overrides[get_checkpoint_store] = lambda: None

    with TestClient(app) as client:
        assert (
            client.post(
                "/api/tasks/delete", json={"task_ids": []}, headers={"X-User-Id": "u1"}
            ).status_code
            == 422
        )
        too_many = [f"t{index}" for index in range(201)]
        assert (
            client.post(
                "/api/tasks/delete", json={"task_ids": too_many}, headers={"X-User-Id": "u1"}
            ).status_code
            == 422
        )


def test_bulk_delete_without_checkpoint_store_still_deletes() -> None:
    app = create_app()
    app.dependency_overrides[get_checkpoint_store] = lambda: None
    repository = build_task_repository()

    with TestClient(app) as client:
        asyncio.run(repository.start_run(task_id="solo", user_id="u1", query="写综述"))
        asyncio.run(repository.finish_run(task_id="solo", result={"status": "completed"}))

        response = client.post(
            "/api/tasks/delete", json={"task_ids": ["solo"]}, headers={"X-User-Id": "u1"}
        )

    assert response.status_code == 200
    assert response.json()["deleted"] == ["solo"]
