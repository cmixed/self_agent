"""团队待办汇总接口测试。

这个端点存在的唯一理由是让侧栏徽标不再依赖团队页挂载，所以测试重点是
**计数口径**：数组按当前用户能处理的范围算，不能把别人待批的条目算进来，
否则徽标会变成一个点不掉的数字。
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_kb_access import Harness


def _summary(harness: Harness, as_user: str) -> dict:
    harness.current["user"] = harness.users[as_user]
    client: TestClient = harness.client()
    response = client.get("/api/team/pending-summary")
    assert response.status_code == 200, response.text
    return response.json()


def test_summary_counts_actionable_shares_only(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    alice_kb = harness.personal_kb("alice")

    # alice 把库共享给 bob（库主直发，直接生效），bob 才有资格对这个库提案
    harness.share(
        kb_id=alice_kb,
        subject_type="user",
        subject_id=harness.users["bob"].user_id,
        caps={"search": True, "list": True, "read": True},
        as_user="alice",
    )
    group = harness.group_repo.create(
        name="算法组",
        description="",
        created_by=harness.users["alice"].user_id,
        created_at="2026-12-01T00:00:00+00:00",
    )

    # bob 不是库主、不是管理员：这条共享进入待审批
    harness.share(
        kb_id=alice_kb,
        subject_type="group",
        subject_id=group.group_id,
        caps={"search": True, "list": True, "read": True},
        as_user="bob",
    )

    admin = _summary(harness, "admin")
    assert admin["pending_shares"] == 1

    # alice 既不是该共享的发起人、也不在被授权分组里：看不到这条待办
    assert _summary(harness, "alice")["pending_shares"] == 0


def test_summary_counts_pending_group_members_for_managers(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    alice = harness.users["alice"]
    client = harness.client()

    harness.current["user"] = alice
    created = client.post("/api/groups", json={"name": "视觉组", "description": ""})
    assert created.status_code == 201, created.text
    group_id = created.json()["group_id"]

    # bob 申请入组：产生一条待审批的入组申请
    harness.current["user"] = harness.users["bob"]
    joined = client.post(f"/api/groups/{group_id}/join")
    assert joined.status_code == 200, joined.text

    # alice 是建组人（自动成为编辑者）：能处理，因此计入她的待办
    summary = _summary(harness, "alice")
    assert summary["pending_group_members"] == 1

    # bob 只是申请人，不能审批自己：不计入
    assert _summary(harness, "bob")["pending_group_members"] == 0


def test_summary_is_zero_when_nothing_pending(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    summary = _summary(harness, "admin")
    assert summary["pending_shares"] == 0
    assert summary["pending_group_members"] == 0
