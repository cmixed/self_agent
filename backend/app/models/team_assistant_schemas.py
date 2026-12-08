"""团队操作提案的请求 / 响应模型，以及给 LLM 的结构化计划契约。

设计要点：**计划里只出现「名字」，不出现 id**。模型记不住 uuid，让它编 id 只会
把幻觉写进执行层；统一用组名 / 用户名 / 库名表达，由服务端解析成 id，解析不到
就作为「不可执行项」带原因返回。这样模型只能提案，能否落地由服务端裁决。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

OpKind = Literal[
    "create_group",
    "add_group_member",
    "set_group_role",
    "remove_group_member",
    "share_kb",
    "create_collection",
]

# 模型常见写法的同义归并：契约要宽，判断交给服务层的白名单
KIND_ALIASES: dict[str, str] = {
    "create_group": "create_group",
    "new_group": "create_group",
    "creategroup": "create_group",
    "add_group_member": "add_group_member",
    "add_member": "add_group_member",
    "addgroupmember": "add_group_member",
    "set_group_role": "set_group_role",
    "set_role": "set_group_role",
    "change_role": "set_group_role",
    "setgrouprole": "set_group_role",
    "remove_group_member": "remove_group_member",
    "remove_member": "remove_group_member",
    "removegroupmember": "remove_group_member",
    "share_kb": "share_kb",
    "share": "share_kb",
    "grant_kb": "share_kb",
    "create_collection": "create_collection",
    "new_collection": "create_collection",
    "createcollection": "create_collection",
}

ROLE_ALIASES: dict[str, str] = {
    "manager": "manager",
    "编辑者": "manager",
    "管理者": "manager",
    "组长": "manager",
    "admin": "manager",
    "member": "member",
    "成员": "member",
    "普通成员": "member",
    "组员": "member",
}

# 模型对同一概念的写法不统一：这里只做**同义归并**，不做语义猜测
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "user": ("member", "member_name", "target_user", "user_name", "username"),
    "group": ("group_name", "target_group"),
    "kb": ("kb_name", "knowledge_base", "kb_title"),
    "kb_names": ("kbs", "kb_list", "knowledge_bases"),
    "subject": ("grantee", "subject_name", "target_subject"),
    "caps": ("capabilities", "permissions", "rights"),
    "name": ("collection_name", "new_name", "title"),
    "description": ("desc",),
}

OpRisk = Literal["normal", "elevated"]

# --- LLM 结构化输出契约（模型只填这些字段） ---


class PlannedOp(BaseModel):
    """一条待执行操作。字段按操作用到哪几个就填哪几个，其余留空。

    所有可选项都接受 ``None``：模型对「本条用不到的字段」习惯返回 null，
    与其让它因为一个空字段整体校验失败，不如在服务端统一归一化——
    **契约要宽、校验要严**，业务判断留给 ``_preview_*``。
    """

    kind: str = Field(
        description=(
            "只能是其中之一：create_group=建分组；add_group_member=把人加进分组；"
            "set_group_role=改组内角色；remove_group_member=把人移出分组；"
            "share_kb=把知识库授权给分组/成员/全团队；create_collection=建资料集并收库"
        )
    )
    summary: str | None = Field(default=None, description="一句话说明这条操作对谁做什么，中文")
    group: str | None = Field(default=None, description="分组名称；建分组时留空")
    user: str | None = Field(default=None, description="成员的用户名或显示名")
    role: str | None = Field(default=None, description="组内角色：manager 或 member")
    kb: str | None = Field(default=None, description="知识库名称")
    subject: str | None = Field(
        default=None, description="授权对象名称：分组名、成员名，或「全团队」"
    )
    subject_type: str | None = Field(default=None, description="授权对象类型：user / group / team")
    caps: dict[str, Any] | None = Field(
        default=None, description='授权能力，形如 {"read": true}；未指定按 read'
    )
    name: str | None = Field(default=None, description="新建分组或新建资料集的名称")
    description: str | None = Field(default=None, description="新建分组或新建资料集的描述")
    kb_names: list[str] | None = Field(default=None, description="资料集要收录的知识库名称")

    @model_validator(mode="before")
    @classmethod
    def _normalise(cls, data: Any) -> Any:
        """把模型的常见写法归并到契约字段上：字段别名、大小写、中文角色。"""
        if not isinstance(data, dict):
            return data
        record = dict(data)
        if "kind" not in record:
            for alias in ("op", "action", "type", "operation", "op_type"):
                if alias in record:
                    record["kind"] = record.pop(alias)
                    break
        kind = record.get("kind")
        if isinstance(kind, str):
            cleaned = kind.strip()
            record["kind"] = KIND_ALIASES.get(cleaned.casefold(), cleaned)

        # 字段别名：模型最常把「成员」写成 member，把「库」写成 kb_name
        for target, aliases in FIELD_ALIASES.items():
            if record.get(target) not in (None, ""):
                continue
            for alias in aliases:
                value = record.get(alias)
                if value in (None, ""):
                    continue
                record[target] = value
                break

        role = record.get("role")
        if isinstance(role, str):
            record["role"] = ROLE_ALIASES.get(role.strip(), role.strip())
        return record


class TeamOpPlan(BaseModel):
    """一次指令解析出的完整计划。"""

    summary: str | None = Field(default=None, description="整体意图概括，一句话")
    ops: list[PlannedOp] = Field(default_factory=list, description="按执行顺序排列的操作")

    @model_validator(mode="before")
    @classmethod
    def _wrap(cls, data: Any) -> Any:
        """容忍「直接给数组」或「把单条操作放在顶层」这两种常见偏差。"""
        if isinstance(data, list):
            return {"ops": data}
        if isinstance(data, dict) and not data.get("ops"):
            if any(key in data for key in ("kind", "op", "action")):
                return {"ops": [data]}
        return data


# --- API：出方案 ---


class PlanRequest(BaseModel):
    instruction: str = Field(min_length=2, max_length=500)
    # 生成即预览：为 True 时不落库，只回一份方案供前端试看
    dry_run: bool = False


class OpDiff(BaseModel):
    field: str
    before: str = ""
    after: str = ""


class ProposalOpOut(BaseModel):
    op_id: str
    kind: str
    summary: str = ""
    target: str = ""
    detail: str = ""
    diff: list[OpDiff] = Field(default_factory=list)
    valid: bool = True
    error: str | None = None
    risk: OpRisk = "normal"


class ProposalOut(BaseModel):
    proposal_id: str
    actor_id: str
    actor_name: str = ""
    instruction: str = ""
    summary: str = ""
    status: str = "pending"
    ops: list[ProposalOpOut] = Field(default_factory=list)
    results: list[dict[str, object]] | None = None
    note: str = ""
    created_at: str = ""
    expires_at: str = ""
    executable_count: int = 0


class ProposalListResponse(BaseModel):
    items: list[ProposalOut] = Field(default_factory=list)
    pending_count: int = 0


# --- API：审批执行 ---


class ConfirmRequest(BaseModel):
    """``approved_op_ids`` 为 None 表示批准全部可执行项；空数组表示全部驳回。"""

    approved_op_ids: list[str] | None = None
    note: str = Field(default="", max_length=200)
