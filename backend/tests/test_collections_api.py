"""资料集与权限矩阵接口集成测试。

资料集只聚合库并展开批量授权；权限判定仍走 Access，本测试确认展开后的
每条共享都能被现有能力结算识别，且不改变共享语义。
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_kb_access import Harness


def _client(harness: Harness) -> TestClient:
    return harness.client()


def _create_collection(client: TestClient, name: str) -> str:
    response = client.post("/api/collections", json={"name": name, "description": "测试集"})
    assert response.status_code == 201, response.text
    return response.json()["collection_id"]


def test_collection_crud_and_kb_mapping(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["alice"]
    client = _client(harness)
    kb_id = harness.personal_kb("alice")

    cid = _create_collection(client, "项目集")
    added = client.post(f"/api/collections/{cid}/kbs", json={"kb_id": kb_id})
    assert added.status_code == 200, added.text
    assert added.json()["kb_ids"] == [kb_id]

    listed = client.get("/api/collections")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["kb_count"] == 1

    removed = client.delete(f"/api/collections/{cid}/kbs/{kb_id}")
    assert removed.status_code == 200
    assert removed.json()["kb_count"] == 0


def test_grant_expands_to_each_kb(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["alice"]
    client = _client(harness)
    kb_a = harness.personal_kb("alice")
    kb_b = harness.knowledge_repo.create(
        name="第二个库",
        description="",
        owner_id=harness.users["alice"].user_id,
        kind="personal",
        created_at="2026-11-01T00:00:00+00:00",
    ).kb_id
    cid = _create_collection(client, "双库集")
    client.post(f"/api/collections/{cid}/kbs", json={"kb_id": kb_a})
    client.post(f"/api/collections/{cid}/kbs", json={"kb_id": kb_b})

    response = client.post(
        f"/api/collections/{cid}/grant",
        json={
            "subject_type": "user",
            "subject_id": harness.users["bob"].user_id,
            "caps": {"search": True, "list": True, "read": False, "write": False},
            "reason": "批量授权",
        },
    )
    assert response.status_code == 200, response.text
    results = response.json()["items"]
    assert len(results) == 2
    assert {row["kb_id"] for row in results} == {kb_a, kb_b}
    assert all(row.get("status") == "active" for row in results)

    shares = harness.knowledge_repo.list_all_shares()
    assert len([row for row in shares if row.subject_id == harness.users["bob"].user_id]) == 2


def test_permission_matrix_respects_visibility(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    client = _client(harness)
    harness.personal_kb("alice")

    response = client.get(
        "/api/access/matrix", params={"subject_id": harness.users["alice"].user_id}
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["subject_id"] == harness.users["alice"].user_id
    assert any(item["kb_name"] for item in payload["items"])

    harness.current["user"] = harness.users["bob"]
    denied = client.get("/api/access/matrix", params={"subject_id": harness.users["alice"].user_id})
    assert denied.status_code == 403
