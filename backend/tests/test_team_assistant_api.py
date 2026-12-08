"""团队操作提案：出方案 → 人工审批 → 执行。

重点验证「AI 只能提案」这条边界：
1. ``plan`` 不写任何业务数据，只留一条待审批的提案；
2. 方案把「执行时必然失败」的项提前标出来（对象不存在、已在组内、越权）；
3. 只批准选中的条目；批准过的提案不能重放（幂等由状态机保证）；
4. 执行中途对象被删 → 逐条失败并落到 ``partial``，不整体回滚；
5. 破坏性指令（删成员 / 删库 / 改密码）在入口就被拒绝，不给「方案看起来能做」的错觉。
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.api.deps import (
    build_database,
    get_current_user,
    get_document_service,
    get_group_service,
    get_knowledge_service,
    get_team_assistant_service,
)
from app.llm.base import ChatMessage, LLMProvider, LLMResponse
from app.main import create_app
from app.memory.collections import CollectionRepository
from app.memory.team_assistant import ProposalRepository
from app.services.collection_service import CollectionService
from app.services.team_assistant_service import TeamAssistantService
from tests.test_kb_access import Harness


class PlanProvider(LLMProvider):
    """返回预设内容；可以是 dict，也可以是「模型实际吐出来的」原始字符串。"""

    name = "plan-fake"

    def __init__(self, payload: dict[str, Any] | str) -> None:
        self.raw = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        self.calls = 0

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.calls += 1
        return LLMResponse(content=self.raw, model="plan-fake")

    async def aclose(self) -> None:
        return None


class SequenceProvider(LLMProvider):
    """按顺序吐出多段内容：验证「第一次不合格、追问一次后成功」。"""

    name = "plan-sequence"

    def __init__(self, contents: list[str]) -> None:
        self.contents = contents
        self.calls = 0

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        index = min(self.calls, len(self.contents) - 1)
        self.calls += 1
        return LLMResponse(content=self.contents[index], model="plan-sequence")

    async def aclose(self) -> None:
        return None


def _service(harness: Harness, payload: dict[str, Any] | str | LLMProvider) -> TeamAssistantService:
    database = build_database()
    collection_repo = CollectionRepository(database)
    return TeamAssistantService(
        proposals=ProposalRepository(database),
        groups=harness.groups,
        group_repo=harness.group_repo,
        collections=CollectionService(
            collection_repo,
            harness.knowledge_repo,
            harness.user_repo,
            harness.access,
            harness.knowledge,
            harness.documents,
        ),
        collection_repo=collection_repo,
        knowledge=harness.knowledge,
        knowledge_repo=harness.knowledge_repo,
        users=harness.user_repo,
        access=harness.access,
        llm=payload if isinstance(payload, LLMProvider) else PlanProvider(payload),
    )


def _client(harness: Harness, service: TeamAssistantService) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_document_service] = lambda: harness.documents
    app.dependency_overrides[get_knowledge_service] = lambda: harness.knowledge
    app.dependency_overrides[get_group_service] = lambda: harness.groups
    app.dependency_overrides[get_team_assistant_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: harness.current["user"]
    harness.current.setdefault("user", harness.users["alice"])
    return TestClient(app)


def _group_id(harness: Harness, name: str) -> str:
    record = harness.group_repo.get_by_name(name)
    assert record is not None
    return record.group_id


def _seed_group(harness: Harness, name: str = "视觉组") -> str:
    group = harness.groups.create(name=name, description="", user=harness.users["admin"])
    harness.groups.add_member(
        group.group_id,
        user_id=harness.users["admin"].user_id,
        role="manager",
        actor=harness.users["admin"],
    )
    return group.group_id


def test_plan_only_proposes_and_writes_nothing(tmp_path: Path) -> None:
    """出方案不改数据：组没建，提案是 pending。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness,
        {"summary": "新建视觉组", "ops": [{"kind": "create_group", "name": "视觉组"}]},
    )
    client = _client(harness, service)

    response = client.post("/api/team/assistant/plan", json={"instruction": "建一个视觉组"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert body["executable_count"] == 1
    assert body["ops"][0]["diff"][0] == {"field": "分组", "before": "不存在", "after": "视觉组"}
    # payload（解析后的 id）不对外暴露
    assert "payload" not in body["ops"][0]
    # 关键：plan 不能真的建组
    assert harness.group_repo.get_by_name("视觉组") is None


def test_plan_marks_missing_objects_as_not_executable(tmp_path: Path) -> None:
    """模型编了不存在的组名：该条标为不可执行，附原因，而不是整体失败。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness,
        {
            "summary": "加人",
            "ops": [
                {"kind": "add_group_member", "group": "不存在的组", "user": "Bob"},
            ],
        },
    )
    client = _client(harness, service)

    response = client.post(
        "/api/team/assistant/plan", json={"instruction": "把 Bob 加进不存在的组"}
    )
    assert response.status_code == 200, response.text
    op = response.json()["ops"][0]
    assert op["valid"] is False
    assert "找不到名为「不存在的组」的分组" in op["error"]
    assert response.json()["executable_count"] == 0


def test_plan_marks_unauthorised_group_as_not_executable(tmp_path: Path) -> None:
    """bob 不是组长：预览阶段就告诉他没有该分组的编辑权。"""
    harness = Harness(tmp_path)
    group_id = _seed_group(harness)
    harness.current["user"] = harness.users["bob"]
    service = _service(
        harness,
        {
            "summary": "拉人",
            "ops": [{"kind": "add_group_member", "group": "视觉组", "user": "Alice"}],
        },
    )
    client = _client(harness, service)

    response = client.post("/api/team/assistant/plan", json={"instruction": "把 Alice 拉进视觉组"})
    assert response.status_code == 200, response.text
    op = response.json()["ops"][0]
    assert op["valid"] is False
    assert "无权" in op["error"]
    # 组里除了 admin 没有别人
    assert harness.group_repo.get_member(group_id, harness.users["alice"].user_id) is None


def test_destructive_instruction_is_refused_at_entry(tmp_path: Path) -> None:
    """删除成员这类不可逆操作：入口直接拒，连方案都不生成。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(harness, {"summary": "", "ops": []})
    client = _client(harness, service)

    response = client.post("/api/team/assistant/plan", json={"instruction": "删除成员 Bob"})
    assert response.status_code == 422
    assert "不在 AI 可代办范围" in response.json()["detail"]


def test_confirm_applies_only_selected_ops(tmp_path: Path) -> None:
    """三条操作只批一条：只执行被勾选的那条。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness,
        {
            "summary": "建组并加两人",
            "ops": [
                {"kind": "create_group", "name": "视觉组"},
                {"kind": "add_group_member", "group": "视觉组", "user": "Alice"},
                {"kind": "add_group_member", "group": "视觉组", "user": "Bob"},
            ],
        },
    )
    client = _client(harness, service)

    plan = client.post("/api/team/assistant/plan", json={"instruction": "建组加人"})
    assert plan.status_code == 200, plan.text
    body = plan.json()
    proposal_id = body["proposal_id"]
    assert body["executable_count"] == 3

    # 只批「建组」+「加 Alice」
    approved = [body["ops"][0]["op_id"], body["ops"][1]["op_id"]]
    done = client.post(
        f"/api/team/assistant/proposals/{proposal_id}/confirm",
        json={"approved_op_ids": approved, "note": "先加一个人看看"},
    )
    assert done.status_code == 200, done.text
    result = done.json()
    assert result["status"] == "applied"
    assert len(result["results"]) == 2

    group_id = _group_id(harness, "视觉组")
    assert harness.group_repo.get_member(group_id, harness.users["alice"].user_id) is not None
    # Bob 没被批准，必须不在组里
    assert harness.group_repo.get_member(group_id, harness.users["bob"].user_id) is None


def test_confirm_is_single_shot(tmp_path: Path) -> None:
    """批准过的提案不能重放。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness, {"summary": "", "ops": [{"kind": "create_group", "name": "视觉组"}]}
    )
    client = _client(harness, service)

    proposal_id = client.post("/api/team/assistant/plan", json={"instruction": "建组"}).json()[
        "proposal_id"
    ]
    first = client.post(f"/api/team/assistant/proposals/{proposal_id}/confirm", json={})
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "applied"

    second = client.post(f"/api/team/assistant/proposals/{proposal_id}/confirm", json={})
    assert second.status_code == 409
    assert "不能重复执行" in second.json()["detail"]


def test_confirm_reports_partial_when_target_disappears(tmp_path: Path) -> None:
    """批准后目标被删：该条失败，其余继续，整体落 partial。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    group_id = _seed_group(harness)
    service = _service(
        harness,
        {
            "summary": "改组内角色并加人",
            "ops": [
                {"kind": "set_group_role", "group": "视觉组", "user": "Admin", "role": "member"},
                {"kind": "add_group_member", "group": "视觉组", "user": "Alice"},
            ],
        },
    )
    client = _client(harness, service)

    body = client.post("/api/team/assistant/plan", json={"instruction": "调整角色"}).json()
    assert body["executable_count"] == 2

    # 方案生成后，组被另一个人删掉了
    harness.group_repo.delete(group_id)

    done = client.post(f"/api/team/assistant/proposals/{body['proposal_id']}/confirm", json={})
    assert done.status_code == 200, done.text
    result = done.json()
    assert result["status"] == "partial"
    statuses = [item["status"] for item in result["results"]]
    assert statuses == ["failed", "failed"]
    assert all(item["message"] for item in result["results"])


def test_reject_has_no_side_effect(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness, {"summary": "", "ops": [{"kind": "create_group", "name": "视觉组"}]}
    )
    client = _client(harness, service)

    proposal_id = client.post("/api/team/assistant/plan", json={"instruction": "建组"}).json()[
        "proposal_id"
    ]
    rejected = client.post(
        f"/api/team/assistant/proposals/{proposal_id}/reject", json={"note": "暂不需要"}
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert harness.group_repo.get_by_name("视觉组") is None


def test_confirm_with_empty_approval_rejects(tmp_path: Path) -> None:
    """approved_op_ids 传空数组 = 全部驳回，不执行任何操作。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness, {"summary": "", "ops": [{"kind": "create_group", "name": "视觉组"}]}
    )
    client = _client(harness, service)

    proposal_id = client.post("/api/team/assistant/plan", json={"instruction": "建组"}).json()[
        "proposal_id"
    ]
    done = client.post(
        f"/api/team/assistant/proposals/{proposal_id}/confirm",
        json={"approved_op_ids": []},
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "rejected"
    assert harness.group_repo.get_by_name("视觉组") is None


def test_other_member_cannot_confirm(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness, {"summary": "", "ops": [{"kind": "create_group", "name": "视觉组"}]}
    )
    client = _client(harness, service)
    proposal_id = client.post("/api/team/assistant/plan", json={"instruction": "建组"}).json()[
        "proposal_id"
    ]

    harness.current["user"] = harness.users["bob"]
    denied = client.post(f"/api/team/assistant/proposals/{proposal_id}/confirm", json={})
    assert denied.status_code == 403
    assert "无权审批" in denied.json()["detail"]


def test_expired_proposal_cannot_be_confirmed(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness, {"summary": "", "ops": [{"kind": "create_group", "name": "视觉组"}]}
    )
    client = _client(harness, service)
    proposal_id = client.post("/api/team/assistant/plan", json={"instruction": "建组"}).json()[
        "proposal_id"
    ]

    with build_database().connect() as connection:
        connection.execute(
            "UPDATE op_proposals SET expires_at = ? WHERE proposal_id = ?",
            ("2000-01-01T00:00:00+00:00", proposal_id),
        )
        connection.commit()

    expired = client.post(f"/api/team/assistant/proposals/{proposal_id}/confirm", json={})
    assert expired.status_code == 409
    assert "过期" in expired.json()["detail"]
    assert harness.group_repo.get_by_name("视觉组") is None


def test_share_op_grants_requested_caps(tmp_path: Path) -> None:
    """授权操作按方案里的能力档位落地，能力级联由 Caps 负责。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["alice"]
    kb_id = harness.personal_kb("alice")
    kb_name = harness.knowledge.get_kb(kb_id).name
    service = _service(
        harness,
        {
            "summary": "授权",
            "ops": [
                {
                    "kind": "share_kb",
                    "kb": kb_name,
                    "subject": "Bob",
                    "subject_type": "user",
                    "caps": {"read": True},
                }
            ],
        },
    )
    client = _client(harness, service)

    body = client.post("/api/team/assistant/plan", json={"instruction": "把库授权给 Bob"}).json()
    assert body["executable_count"] == 1, body
    done = client.post(f"/api/team/assistant/proposals/{body['proposal_id']}/confirm", json={})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "applied"

    caps = harness.access.resolve(harness.users["bob"].user_id, is_admin=False).kb_caps(kb_id)
    assert caps.read is True
    # write 未授予
    assert caps.write is False


def test_plan_tolerates_fenced_json_and_field_aliases(tmp_path: Path) -> None:
    """回归：真实模型会带 Markdown 围栏、用 op/member 字段名、把角色写成中文。

    这三点都曾让整份方案解析失败——契约要宽，判断留在服务端。
    """
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    raw = """
## 操作计划

```json
{"summary": "建组加人", "ops": [
  {"op": "create_group", "group": "视觉组"},
  {"op": "add_group_member", "group": "视觉组", "member": "Alice"},
  {"op": "set_group_role", "group": "视觉组", "member": "Alice", "role": "编辑者"}
]}
```
"""
    service = _service(harness, raw)
    client = _client(harness, service)

    response = client.post("/api/team/assistant/plan", json={"instruction": "建组并加人"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["executable_count"] == 3, body
    kinds = [op["kind"] for op in body["ops"]]
    assert kinds == ["create_group", "add_group_member", "set_group_role"]


def test_second_attempt_recovers_after_unparsable_output(tmp_path: Path) -> None:
    """第一次输出不是 JSON：追问一次，第二次成功，不把错误抛给用户。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    provider = SequenceProvider(
        [
            "抱歉，我需要更多信息才能规划。",
            json.dumps(
                {"summary": "建组", "ops": [{"kind": "create_group", "name": "视觉组"}]},
                ensure_ascii=False,
            ),
        ]
    )
    service = _service(harness, provider)
    client = _client(harness, service)

    response = client.post("/api/team/assistant/plan", json={"instruction": "建一个视觉组"})
    assert response.status_code == 200, response.text
    assert response.json()["executable_count"] == 1
    assert provider.calls == 2


def test_unparsable_output_fails_after_one_retry(tmp_path: Path) -> None:
    """两次都解析不了才报错；错误信息是给人看的，不含 traceback。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    provider = SequenceProvider(["不是 JSON", "仍然不是 JSON"])
    service = _service(harness, provider)
    client = _client(harness, service)

    response = client.post("/api/team/assistant/plan", json={"instruction": "随便做点什么"})
    assert response.status_code == 422
    assert "换一种更具体的说法" in response.json()["detail"]
    assert provider.calls == 2


def test_member_name_falls_back_to_name_field(tmp_path: Path) -> None:
    """回归：模型有时把成员名写进 name 而不是 user，仍要能解析。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    group_id = _seed_group(harness)
    service = _service(
        harness,
        {
            "summary": "加人",
            "ops": [
                {"kind": "add_group_member", "group": "视觉组", "name": "Alice"},
            ],
        },
    )
    client = _client(harness, service)

    body = client.post(
        "/api/team/assistant/plan", json={"instruction": "把 Alice 加进视觉组"}
    ).json()
    assert body["executable_count"] == 1, body

    done = client.post(f"/api/team/assistant/proposals/{body['proposal_id']}/confirm", json={})
    assert done.status_code == 200, done.text
    member = harness.group_repo.get_member(group_id, harness.users["alice"].user_id)
    assert member is not None and member.is_active


def test_role_change_on_member_joined_in_same_plan(tmp_path: Path) -> None:
    """回归：「先加人、再改角色」的两步不能因为「此刻还不在组里」被判死。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    group_id = _seed_group(harness)
    service = _service(
        harness,
        {
            "summary": "加人并设为编辑者",
            "ops": [
                {"kind": "add_group_member", "group": "视觉组", "user": "Alice"},
                {"kind": "set_group_role", "group": "视觉组", "user": "Alice", "role": "manager"},
            ],
        },
    )
    client = _client(harness, service)

    body = client.post(
        "/api/team/assistant/plan", json={"instruction": "把 Alice 加进视觉组做编辑者"}
    ).json()
    assert body["executable_count"] == 2, body

    done = client.post(f"/api/team/assistant/proposals/{body['proposal_id']}/confirm", json={})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "applied"

    member = harness.group_repo.get_member(group_id, harness.users["alice"].user_id)
    assert member is not None
    assert member.role == "manager"


def test_role_change_targets_group_created_in_same_plan(tmp_path: Path) -> None:
    """回归：模型常拆成「先加人、再改角色」，第二步不能因组还没建而判死。"""
    harness = Harness(tmp_path)
    harness.current["user"] = harness.users["admin"]
    service = _service(
        harness,
        {
            "summary": "建组并设编辑者",
            "ops": [
                {"kind": "create_group", "name": "视觉组"},
                {"kind": "add_group_member", "group": "视觉组", "user": "Alice"},
                {"kind": "set_group_role", "group": "视觉组", "user": "Alice", "role": "manager"},
            ],
        },
    )
    client = _client(harness, service)

    body = client.post("/api/team/assistant/plan", json={"instruction": "建组加人设编辑者"}).json()
    assert body["executable_count"] == 3, body

    done = client.post(f"/api/team/assistant/proposals/{body['proposal_id']}/confirm", json={})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "applied"

    group_id = _group_id(harness, "视觉组")
    member = harness.group_repo.get_member(group_id, harness.users["alice"].user_id)
    assert member is not None
    assert member.role == "manager"
