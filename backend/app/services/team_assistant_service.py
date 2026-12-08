"""团队操作提案：自然语言 → 声明式计划 → 人工审批 → 执行。

三条边界，任何改动都不能打破：

1. **AI 只出计划，不执行**。``plan()`` 不写业务数据，只写 ``op_proposals`` 一行。
2. **执行回到既有 service**。``confirm()`` 逐条调用 ``GroupService`` /
   ``KnowledgeService`` / ``CollectionService``，由 :mod:`app.services.access`
   结算权限——AI 拿不到任何绕过权限引擎的路径（同 AGENTS.md §4.1）。
3. **计划里只有名字，没有 id**。模型负责翻译意图，服务端负责把名字解析成
   真实对象；解析不到就是「不可执行项」，带原因交给审批人看，而不是猜。

预览阶段尽量把「执行时必然失败」的项提前标出来（对象不存在、已在组内、
会移除最后一个编辑者、无该分组管理权），让审批人看到的是**可执行性报告**，
而不是一堆等执行时才炸的乐观清单。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError

from app.llm.base import ChatMessage, LLMProvider, LLMResponseFormatError
from app.memory.collections import CollectionRepository
from app.memory.groups import (
    ROLE_GROUP_MANAGER,
    ROLE_GROUP_MEMBER,
    GroupMemberRecord,
    GroupRecord,
    GroupRepository,
)
from app.memory.knowledge import (
    SUBJECT_GROUP,
    SUBJECT_TEAM,
    SUBJECT_USER,
    KbRecord,
    KnowledgeRepository,
)
from app.memory.team_assistant import (
    STATUS_APPLIED,
    STATUS_EXPIRED,
    STATUS_PARTIAL,
    STATUS_PENDING,
    STATUS_REJECTED,
    ProposalRecord,
    ProposalRepository,
    new_proposal_id,
)
from app.memory.users import UserRecord, UserRepository
from app.models.team_assistant_schemas import PlannedOp, TeamOpPlan
from app.services.access import AccessService, Caps
from app.services.collection_service import CollectionError, CollectionService
from app.services.group_service import GroupError, GroupService
from app.services.knowledge_service import KnowledgeError, KnowledgeService

# 单次指令允许的最大操作数：防止一句「把所有人都加进所有组」把审批台淹掉
MAX_OPS = 20
# 提案存活时间：过期后必须重新生成，避免拿旧快照批准一个已经变了的世界
PROPOSAL_TTL_MINUTES = 30
# 注入提示词的对象上限（团队规模远小于此，留个防御性边界）
SNAPSHOT_LIMIT = 200

KIND_LABEL: dict[str, str] = {
    "create_group": "新建分组",
    "add_group_member": "加入分组",
    "set_group_role": "调整组内角色",
    "remove_group_member": "移出分组",
    "share_kb": "授权知识库",
    "create_collection": "新建资料集",
}

ROLE_LABEL: dict[str, str] = {
    ROLE_GROUP_MANAGER: "组内编辑者",
    ROLE_GROUP_MEMBER: "组内成员",
}

SUBJECT_LABEL: dict[str, str] = {
    SUBJECT_USER: "成员",
    SUBJECT_GROUP: "分组",
    SUBJECT_TEAM: "全团队",
}

# 明确不做的操作：连计划都不生成，避免「方案看起来能做」的误导
REFUSED_HINTS = ("删除成员", "删掉成员", "删除知识库", "删除资料集", "改密码", "签发密钥")


class TeamAssistantError(Exception):
    def __init__(self, message: str, *, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(moment: datetime) -> str:
    return moment.isoformat()


def _normalize(value: str) -> str:
    return value.strip().casefold()


def _is_expired(record: ProposalRecord) -> bool:
    if not record.pending:
        return False
    try:
        deadline = datetime.fromisoformat(record.expires_at)
    except ValueError:
        return False
    return _now() > deadline


def _effective_status(record: ProposalRecord) -> str:
    return STATUS_EXPIRED if _is_expired(record) else record.status


class _Index:
    """一次请求内的名字 → 真实对象索引。"""

    def __init__(
        self,
        *,
        users: list[UserRecord],
        groups: list[GroupRecord],
        kbs: list[KbRecord],
        groups_repo: GroupRepository,
        collections: CollectionRepository,
    ) -> None:
        self.users = users
        self.groups = groups
        self.kbs = kbs
        self._groups_repo = groups_repo
        self._collections = collections
        # 本份计划里「即将新建」的分组名：让「先建组、再加人」在同一次
        # 预览里就能互相看见，否则第二条会被误判成「分组不存在」
        self.draft_groups: set[str] = set()
        # 本份计划里「即将加入」的 (分组名, 成员 id)：同理，让「先加人、
        # 再改角色」的第二条不因为「此刻还不在组里」被判死
        self.draft_members: set[tuple[str, str]] = set()

    def is_draft_group(self, query: str) -> bool:
        return _normalize(query) in self.draft_groups

    def mark_draft_group(self, name: str) -> None:
        self.draft_groups.add(_normalize(name))

    def mark_draft_member(self, group_name: str, user_id: str) -> None:
        self.draft_members.add((_normalize(group_name), user_id))

    def is_draft_member(self, group_name: str, user_id: str) -> bool:
        return (_normalize(group_name), user_id) in self.draft_members

    # --- 名字解析：精确 id → 精确名 → 忽略大小写 → 包含 ---

    @staticmethod
    def _pick(candidates: list[tuple[str, str]], query: str) -> tuple[str, str] | None:
        needle = _normalize(query)
        if not needle:
            return None
        for key, name in candidates:
            if _normalize(key) == needle or _normalize(name) == needle:
                return key, name
        for key, name in candidates:
            if needle in _normalize(name) or needle in _normalize(key):
                return key, name
        return None

    def user(self, query: str) -> UserRecord | None:
        pairs = [(item.user_id, item.display_name or item.username or "") for item in self.users]
        hit = self._pick(pairs, query)
        if hit is None:
            # 用户名常被写成英文，额外按 username 再匹配一次
            pairs = [(item.user_id, item.username or "") for item in self.users]
            hit = self._pick(pairs, query)
        if hit is None:
            return None
        return next((item for item in self.users if item.user_id == hit[0]), None)

    def group(self, query: str) -> GroupRecord | None:
        pairs = [(item.group_id, item.name) for item in self.groups]
        hit = self._pick(pairs, query)
        if hit is None:
            return None
        return next((item for item in self.groups if item.group_id == hit[0]), None)

    def kb(self, query: str) -> KbRecord | None:
        pairs = [(item.kb_id, item.name) for item in self.kbs]
        hit = self._pick(pairs, query)
        if hit is None:
            return None
        return next((item for item in self.kbs if item.kb_id == hit[0]), None)

    def collection_exists(self, name: str) -> bool:
        return self._collections.get_by_name(name.strip()) is not None

    def member(self, group: GroupRecord, user_id: str) -> GroupMemberRecord | None:
        return self._groups_repo.get_member(group.group_id, user_id)

    def managers(self, group: GroupRecord) -> int:
        return sum(
            1
            for item in self._groups_repo.list_members(group.group_id)
            if item.is_active and item.is_manager
        )


def _diff(field: str, before: str, after: str) -> dict[str, str]:
    return {"field": field, "before": before, "after": after}


def _extract_json(content: str) -> str | None:
    """从模型输出里抠出 JSON 主体。

    ``json_mode`` 并不保证纯 JSON——实测 DeepSeek 仍会带「## 操作计划」标题和
    ```` ```json ```` 围栏。与其指望模型守规矩，不如在这里做一次提取：
    只有连花括号都找不到时才算真的解析不了。
    """
    text = content.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    return text[start : end + 1]


def _invalid(op_id: str, kind: str, target: str, error: str) -> dict[str, object]:
    return {
        "op_id": op_id,
        "kind": kind,
        "summary": "",
        "target": target,
        "detail": KIND_LABEL.get(kind, kind),
        "diff": [],
        "valid": False,
        "error": error,
        "risk": "normal",
        "payload": {},
    }


class TeamAssistantService:
    def __init__(
        self,
        *,
        proposals: ProposalRepository,
        groups: GroupService,
        group_repo: GroupRepository,
        collections: CollectionService,
        collection_repo: CollectionRepository,
        knowledge: KnowledgeService,
        knowledge_repo: KnowledgeRepository,
        users: UserRepository,
        access: AccessService,
        llm: LLMProvider,
    ) -> None:
        self._proposals = proposals
        self._groups = groups
        self._group_repo = group_repo
        self._collections = collections
        self._collection_repo = collection_repo
        self._knowledge = knowledge
        self._knowledge_repo = knowledge_repo
        self._users = users
        self._access = access
        self._llm = llm

    # --- 出方案 ---

    async def plan(
        self, instruction: str, *, user: UserRecord, dry_run: bool = False
    ) -> ProposalRecord:
        text = instruction.strip()
        if not text:
            raise TeamAssistantError("指令不能为空", status=422)
        refused = next((word for word in REFUSED_HINTS if word in text), None)
        if refused is not None:
            raise TeamAssistantError(
                f"「{refused}」不在 AI 可代办范围内：这类不可逆或涉及凭据的操作"
                "必须在界面上亲自完成",
                status=422,
            )

        index = self._build_index()
        try:
            raw = await self._ask_plan(self._messages(text, index))
        except LLMResponseFormatError as exc:
            raise TeamAssistantError(
                "没能把这条指令解析成可执行操作，请换一种更具体的说法", status=422
            ) from exc

        if not raw.ops:
            raise TeamAssistantError(raw.summary or "没有从指令里识别出可执行的操作", status=422)

        ops = [
            self._preview(op, index, user, position)
            for position, op in enumerate(raw.ops[:MAX_OPS], start=1)
        ]
        summary = raw.summary or ""
        if len(raw.ops) > MAX_OPS:
            summary = f"{summary}（指令涉及 {len(raw.ops)} 项，仅保留前 {MAX_OPS} 项）"

        moment = _now()
        expires_at = _iso(moment + timedelta(minutes=PROPOSAL_TTL_MINUTES))
        if dry_run:
            return ProposalRecord(
                proposal_id="",
                actor_id=user.user_id,
                instruction=text,
                summary=summary,
                status=STATUS_PENDING,
                plan=ops,
                result=None,
                note="",
                decided_by=None,
                decided_at=None,
                created_at=_iso(moment),
                expires_at=expires_at,
            )
        return self._proposals.create(
            proposal_id=new_proposal_id(),
            actor_id=user.user_id,
            instruction=text,
            summary=summary,
            plan=ops,
            created_at=_iso(moment),
            expires_at=expires_at,
        )

    async def _ask_plan(self, messages: list[ChatMessage]) -> TeamOpPlan:
        """问一次，失败追一次；仍然失败就如实报错，不无限重试。"""
        attempt = list(messages)
        last_error: Exception | None = None
        for _ in range(2):
            response = await self._llm.chat(attempt, temperature=0.0, json_mode=True)
            payload = _extract_json(response.content)
            if payload is not None:
                try:
                    return TeamOpPlan.model_validate_json(payload)
                except ValidationError as exc:
                    last_error = exc
            attempt = [
                *attempt,
                ChatMessage(role="assistant", content=response.content),
                ChatMessage(
                    role="user",
                    content=(
                        "上一次输出无法解析。请只输出一个 JSON 对象，形如 "
                        '{"summary": "一句话概括", "ops": [{"kind": "create_group", '
                        '"name": "视觉组", "summary": "新建分组「视觉组」"}]}。'
                        "不要 Markdown 代码块，不要任何解释文字；字段名必须是 kind。"
                    ),
                ),
            ]
        raise LLMResponseFormatError("计划 JSON 解析失败（重试 1 次后放弃）") from last_error

    def _build_index(self) -> _Index:
        return _Index(
            users=self._users.list_all(),
            groups=self._group_repo.list_all(),
            kbs=self._knowledge_repo.list_all(),
            groups_repo=self._group_repo,
            collections=self._collection_repo,
        )

    def _snapshot(self, index: _Index) -> str:
        lines: list[str] = []
        member_rows = [
            f"{item.display_name or item.username}（用户名 {item.username or '无'}，"
            f"{'管理员' if item.is_admin else '成员'}）"
            for item in index.users[:SNAPSHOT_LIMIT]
        ]
        lines.append("成员：" + ("、".join(member_rows) if member_rows else "（暂无）"))

        group_rows: list[str] = []
        for group in index.groups[:SNAPSHOT_LIMIT]:
            active = [
                item for item in self._group_repo.list_members(group.group_id) if item.is_active
            ]
            names = [
                f"{self._user_name(index, item.user_id)}/{'编辑者' if item.is_manager else '成员'}"
                for item in active
            ]
            group_rows.append(f"{group.name}（{len(active)} 人：{'、'.join(names) or '空'}）")
        lines.append("分组：" + ("、".join(group_rows) if group_rows else "（暂无）"))

        kb_rows = [
            f"{item.name}（{item.owner_id[:8]} 所有）" for item in index.kbs[:SNAPSHOT_LIMIT]
        ]
        lines.append("知识库：" + ("、".join(kb_rows) if kb_rows else "（暂无）"))

        collection_rows = [item.name for item in self._collection_repo.list_all()[:SNAPSHOT_LIMIT]]
        lines.append("资料集：" + ("、".join(collection_rows) if collection_rows else "（暂无）"))
        return "\n".join(lines)

    @staticmethod
    def _user_name(index: _Index, user_id: str) -> str:
        found = next((item for item in index.users if item.user_id == user_id), None)
        if found is None:
            return user_id[:8]
        return found.display_name or found.username or user_id[:8]

    def _messages(self, instruction: str, index: _Index) -> list[ChatMessage]:
        system = (
            "你是团队知识库系统的操作规划器。把管理员的一句话指令翻译成结构化操作序列。\n"
            "规则：\n"
            "1. 只输出计划，不执行；对象名必须照抄下方清单，不要编造、不要编 id。\n"
            "2. 只能用这些操作：create_group（建分组）、add_group_member（入组）、"
            "set_group_role（改组内角色）、remove_group_member（移出分组）、"
            "share_kb（把知识库授权给分组/成员/全团队）、"
            "create_collection（建资料集并收录知识库）。\n"
            "3. 删除成员、删除知识库、删除资料集、改密码、签发密钥都**不在能力范围**："
            "遇到这类指令返回空 ops，并在 summary 里说明「不支持该操作」。\n"
            "4. 按依赖顺序排列：先建分组再加人；先建资料集再收库。\n"
            "5. 一条指令含多件事时拆成多条 ops，每条只做一件事；同一件事不要重复。\n"
            "6. 授权对象写名字即可（如「视觉组」「张三」「全团队」），subject_type 填 "
            "group / user / team。\n"
            "7. **只输出一个 JSON 对象**，字段名必须是 kind；不要 Markdown 代码块、"
            "不要任何前后说明文字。形如：\n"
            '{"summary": "一句话概括", "ops": [{"kind": "create_group", "name": "视觉组", '
            '"summary": "新建分组「视觉组」"}]}\n\n'
            f"当前团队清单：\n{self._snapshot(index)}"
        )
        return [
            ChatMessage(role="system", content=system),
            ChatMessage(role="user", content=instruction),
        ]

    # --- 预览：把一条计划翻译成「可执行性报告」 ---

    def _preview(
        self, op: PlannedOp, index: _Index, user: UserRecord, position: int
    ) -> dict[str, object]:
        op_id = f"op-{position}"
        kind = op.kind
        try:
            if kind == "create_group":
                return self._preview_create_group(op, index, user, op_id)
            if kind == "add_group_member":
                return self._preview_add_member(op, index, user, op_id)
            if kind == "set_group_role":
                return self._preview_set_role(op, index, user, op_id)
            if kind == "remove_group_member":
                return self._preview_remove_member(op, index, user, op_id)
            if kind == "share_kb":
                return self._preview_share(op, index, user, op_id)
            if kind == "create_collection":
                return self._preview_collection(op, index, user, op_id)
        except Exception as exc:  # 单条解析异常不能拖垮整份方案
            return _invalid(op_id, kind, op.summary or "", f"无法解析这条操作：{exc}")
        return _invalid(op_id, kind, op.summary or "", f"不支持的操作类型：{kind}")

    def _preview_create_group(
        self, op: PlannedOp, index: _Index, user: UserRecord, op_id: str
    ) -> dict[str, object]:
        name = (op.name or op.group or "").strip()
        if not name:
            return _invalid(op_id, op.kind, "", "缺少分组名称")
        if len(name) > 40:
            return _invalid(op_id, op.kind, name, "分组名称超过 40 字")
        existing = self._group_repo.get_by_name(name)
        if existing is not None:
            return _invalid(op_id, op.kind, name, f"已有同名分组「{name}」")
        # 先登记：同一份计划后续的「加人」要能看到这个还不存在的组
        index.mark_draft_group(name)
        return {
            "op_id": op_id,
            "kind": op.kind,
            "summary": op.summary or f"新建分组「{name}」",
            "target": name,
            "detail": op.description or "创建后可在分组里继续加人",
            "diff": [_diff("分组", "不存在", name)],
            "valid": True,
            "error": None,
            "risk": "normal",
            "payload": {"name": name, "description": (op.description or "").strip()},
        }

    def _preview_add_member(
        self, op: PlannedOp, index: _Index, user: UserRecord, op_id: str
    ) -> dict[str, object]:
        group = index.group(op.group or "")
        draft = group is None and index.is_draft_group(op.group or "")
        if group is None and not draft:
            return _invalid(
                op_id, op.kind, op.group or "", f"找不到名为「{op.group or '空'}」的分组"
            )
        group_name = group.name if group is not None else (op.group or "").strip()
        if group is not None and not self._can_manage_group(group, user, index):
            return _invalid(op_id, op.kind, group_name, "你不是该分组的编辑者，无权加人")
        target = index.user(op.user or op.name or "")
        if target is None:
            return _invalid(
                op_id,
                op.kind,
                op.user or op.name or "",
                f"找不到名为「{op.user or op.name or '空'}」的成员",
            )
        role = (op.role or ROLE_GROUP_MEMBER).strip()
        if role not in (ROLE_GROUP_MANAGER, ROLE_GROUP_MEMBER):
            return _invalid(op_id, op.kind, target.display_name, f"不支持的角色：{role}")
        existing = index.member(group, target.user_id) if group is not None else None
        if existing is not None and existing.is_active:
            current = ROLE_LABEL.get(existing.role, existing.role)
            return _invalid(
                op_id,
                op.kind,
                target.display_name,
                f"{target.display_name} 已在「{group_name}」（{current}）",
            )
        before = "待审批" if existing is not None else ("本次新建" if draft else "不在组内")
        # 登记：同批后续的「改角色」要能看到这个人即将在组里
        index.mark_draft_member(group_name, target.user_id)
        before_role = ROLE_LABEL.get(existing.role, existing.role) if existing is not None else "—"
        return {
            "op_id": op_id,
            "kind": op.kind,
            "summary": op.summary or f"把 {target.display_name} 加入「{group_name}」",
            "target": f"{group_name} / {target.display_name}",
            "detail": f"角色：{ROLE_LABEL[role]}",
            "diff": [
                _diff("状态", before, "在组内"),
                _diff("角色", before_role, ROLE_LABEL[role]),
            ],
            "valid": True,
            "error": None,
            "risk": "normal",
            "payload": {
                # 本次计划里新建的组此刻还没有 id：执行时按名字从提案内映射取
                "group_id": group.group_id if group is not None else "",
                "group_name": group_name,
                "user_id": target.user_id,
                "role": role,
            },
        }

    def _preview_set_role(
        self, op: PlannedOp, index: _Index, user: UserRecord, op_id: str
    ) -> dict[str, object]:
        group = index.group(op.group or "")
        draft = group is None and index.is_draft_group(op.group or "")
        if group is None and not draft:
            return _invalid(
                op_id, op.kind, op.group or "", f"找不到名为「{op.group or '空'}」的分组"
            )
        group_name = group.name if group is not None else (op.group or "").strip()
        if group is not None and not self._can_manage_group(group, user, index):
            return _invalid(op_id, op.kind, group_name, "你不是该分组的编辑者，无权调整角色")
        target = index.user(op.user or op.name or "")
        if target is None:
            return _invalid(
                op_id,
                op.kind,
                op.user or op.name or "",
                f"找不到名为「{op.user or op.name or '空'}」的成员",
            )
        role = (op.role or "").strip()
        if role not in (ROLE_GROUP_MANAGER, ROLE_GROUP_MEMBER):
            return _invalid(op_id, op.kind, target.display_name, f"不支持的角色：{role or '空'}")
        existing = index.member(group, target.user_id) if group is not None else None
        joining = draft or index.is_draft_member(group_name, target.user_id)
        if existing is None and not joining:
            return _invalid(
                op_id, op.kind, target.display_name, f"{target.display_name} 不在「{group_name}」里"
            )
        if existing is not None and not existing.is_active:
            return _invalid(
                op_id, op.kind, target.display_name, f"{target.display_name} 不在「{group_name}」里"
            )
        if existing is not None and role == existing.role:
            return _invalid(
                op_id,
                op.kind,
                target.display_name,
                f"角色已经是{ROLE_LABEL[role]}，无需调整",
            )
        before = (
            ROLE_LABEL.get(existing.role, existing.role) if existing is not None else "加入后待定"
        )
        return {
            "op_id": op_id,
            "kind": op.kind,
            "summary": op.summary
            or f"把 {target.display_name} 在「{group_name}」的角色改为{ROLE_LABEL[role]}",
            "target": f"{group_name} / {target.display_name}",
            "detail": "改角色会同时改变该成员的审批权",
            "diff": [_diff("角色", before, ROLE_LABEL[role])],
            "valid": True,
            "error": None,
            "risk": "elevated" if role == ROLE_GROUP_MEMBER else "normal",
            "payload": {
                "group_id": group.group_id if group is not None else "",
                "group_name": group_name,
                "user_id": target.user_id,
                "role": role,
            },
        }

    def _preview_remove_member(
        self, op: PlannedOp, index: _Index, user: UserRecord, op_id: str
    ) -> dict[str, object]:
        group = index.group(op.group or "")
        if group is None and index.is_draft_group(op.group or ""):
            return _invalid(
                op_id,
                op.kind,
                op.group or "",
                "这个分组是本次计划新建的，此时还没有可移除的成员",
            )
        if group is None:
            return _invalid(
                op_id, op.kind, op.group or "", f"找不到名为「{op.group or '空'}」的分组"
            )
        if not self._can_manage_group(group, user, index):
            return _invalid(op_id, op.kind, group.name, "你不是该分组的编辑者，无权移除成员")
        target = index.user(op.user or op.name or "")
        if target is None:
            return _invalid(
                op_id,
                op.kind,
                op.user or op.name or "",
                f"找不到名为「{op.user or op.name or '空'}」的成员",
            )
        existing = index.member(group, target.user_id)
        if existing is None or not existing.is_active:
            return _invalid(
                op_id, op.kind, target.display_name, f"{target.display_name} 不在「{group.name}」里"
            )
        if existing.is_manager and index.managers(group) <= 1:
            return _invalid(
                op_id, op.kind, target.display_name, "该分组只剩这一位编辑者，移除后将无人能审批"
            )
        return {
            "op_id": op_id,
            "kind": op.kind,
            "summary": op.summary or f"把 {target.display_name} 移出「{group.name}」",
            "target": f"{group.name} / {target.display_name}",
            "detail": "移出后该成员不再通过该分组获得知识库权限",
            "diff": [_diff("状态", "在组内", "移出分组")],
            "valid": True,
            "error": None,
            "risk": "elevated",
            "payload": {"group_id": group.group_id, "user_id": target.user_id},
        }

    def _preview_share(
        self, op: PlannedOp, index: _Index, user: UserRecord, op_id: str
    ) -> dict[str, object]:
        kb = index.kb(op.kb or "")
        if kb is None:
            return _invalid(op_id, op.kind, op.kb or "", f"找不到名为「{op.kb or '空'}」的知识库")
        access = self._access.resolve(user.user_id, is_admin=user.is_admin)
        if not (access.manage_kb(kb.kb_id) or access.kb_caps(kb.kb_id).read):
            return _invalid(op_id, op.kind, kb.name, "你对这个知识库没有管理权，不能对外授权")

        subject_type, subject_id, subject_name, error = self._resolve_subject(op, index)
        if error is not None:
            return _invalid(op_id, op.kind, op.subject or "", error)
        assert subject_id is not None  # error 为 None 时 subject_id 必然有值

        caps = self._caps_of(op.caps)
        if caps.is_empty:
            return _invalid(op_id, op.kind, kb.name, "至少要授予一项能力")

        return {
            "op_id": op_id,
            "kind": op.kind,
            "summary": op.summary
            or f"把「{kb.name}」授权给{SUBJECT_LABEL[subject_type]}「{subject_name}」",
            "target": f"{kb.name} → {subject_name}",
            "detail": f"能力：{caps.describe()}",
            "diff": [
                _diff("共享对象", "无", f"{SUBJECT_LABEL[subject_type]}：{subject_name}"),
                _diff("能力", "无", caps.describe()),
            ],
            "valid": True,
            "error": None,
            "risk": "normal",
            "payload": {
                "kb_id": kb.kb_id,
                "subject_type": subject_type,
                "subject_id": subject_id,
                "caps": caps.as_dict(),
            },
        }

    def _resolve_subject(
        self, op: PlannedOp, index: _Index
    ) -> tuple[str, str | None, str, str | None]:
        """把「授权对象」解析成 (类型, id, 展示名, 错误)。"""
        declared = (op.subject_type or "").strip()
        query = (op.subject or "").strip()

        if declared == SUBJECT_TEAM or query in ("全团队", "全体成员", "所有人", "team"):
            return SUBJECT_TEAM, "team", "全团队", None

        if declared == SUBJECT_GROUP:
            group = index.group(query)
            if group is None:
                return "", None, query, f"找不到名为「{query}」的分组"
            return SUBJECT_GROUP, group.group_id, group.name, None

        if declared == SUBJECT_USER:
            target = index.user(query)
            if target is None:
                return "", None, query, f"找不到名为「{query}」的成员"
            return SUBJECT_USER, target.user_id, target.display_name, None

        # 没声明类型：先当分组，再当成员，最后当全团队
        group = index.group(query)
        if group is not None:
            return SUBJECT_GROUP, group.group_id, group.name, None
        target = index.user(query)
        if target is not None:
            return SUBJECT_USER, target.user_id, target.display_name, None
        return "", None, query, f"找不到授权对象「{query}」，既不是分组也不是成员"

    @staticmethod
    def _caps_of(raw: dict[str, object] | None) -> Caps:
        # 模型可能给 {"read": true}、{"read": null} 或干脆不给：缺省按「可读」，
        # 其余项一律按真值转 bool，能力级联交给 Caps.of
        if not raw:
            return Caps.of(read=True)
        return Caps.of(
            search=bool(raw.get("search")),
            list=bool(raw.get("list")),
            read=bool(raw.get("read")),
            write=bool(raw.get("write")),
        )

    def _preview_collection(
        self, op: PlannedOp, index: _Index, user: UserRecord, op_id: str
    ) -> dict[str, object]:
        name = (op.name or "").strip()
        if not name:
            return _invalid(op_id, op.kind, "", "缺少资料集名称")
        if len(name) > 40:
            return _invalid(op_id, op.kind, name, "资料集名称超过 40 字")
        if index.collection_exists(name):
            return _invalid(op_id, op.kind, name, f"已有同名资料集「{name}」")

        wanted = [item for item in (op.kb_names or []) if item.strip()]
        resolved: list[KbRecord] = []
        missing: list[str] = []
        for raw in wanted:
            found = index.kb(raw)
            if found is None:
                missing.append(raw)
            else:
                resolved.append(found)
        if missing:
            return _invalid(
                op_id,
                op.kind,
                name,
                "找不到这些知识库：" + "、".join(missing),
            )

        diff = [_diff("资料集", "不存在", name)]
        if resolved:
            diff.append(_diff("收录知识库", "无", "、".join(item.name for item in resolved)))
        return {
            "op_id": op_id,
            "kind": op.kind,
            "summary": op.summary
            or (
                f"新建资料集「{name}」并收录 {len(resolved)} 个知识库"
                if resolved
                else f"新建资料集「{name}」"
            ),
            "target": name,
            "detail": op.description or "资料集只做聚合与批量授权，不继承权限",
            "diff": diff,
            "valid": True,
            "error": None,
            "risk": "normal",
            "payload": {
                "name": name,
                "description": (op.description or "").strip(),
                "kb_ids": [item.kb_id for item in resolved],
            },
        }

    def _can_manage_group(self, group: GroupRecord, user: UserRecord, index: _Index) -> bool:
        if user.is_admin:
            return True
        member = index.member(group, user.user_id)
        return bool(member and member.is_active and member.is_manager)

    # --- 审批与执行 ---

    async def confirm(
        self,
        proposal_id: str,
        *,
        approved_op_ids: list[str] | None,
        note: str,
        user: UserRecord,
    ) -> ProposalRecord:
        record = self._proposals.get(proposal_id)
        if record is None:
            raise TeamAssistantError("提案不存在", status=404)
        if record.actor_id != user.user_id and not user.is_admin:
            raise TeamAssistantError("这条提案不是你生成的，无权审批", status=403)
        if not record.pending:
            raise TeamAssistantError(
                f"提案已经是「{_effective_status(record)}」状态，不能重复执行", status=409
            )
        if _is_expired(record):
            raise TeamAssistantError("提案已过期，请重新生成", status=409)

        executable = {str(op["op_id"]) for op in record.plan if bool(op.get("valid"))}
        if approved_op_ids is None:
            approved = executable
        else:
            approved = {item for item in approved_op_ids} & executable

        moment = _iso(_now())
        if not approved:
            ok = self._proposals.decide(
                proposal_id,
                status=STATUS_REJECTED,
                decided_by=user.user_id,
                decided_at=moment,
                note=note or "全部驳回",
                result=[],
            )
            if not ok:
                raise TeamAssistantError("提案状态已变化，请刷新后重试", status=409)
            refreshed = self._proposals.get(proposal_id)
            assert refreshed is not None
            return refreshed

        results: list[dict[str, object]] = []
        # 提案内 name → id：让「同批新建的组」被后续加人操作认出来
        draft_ids: dict[str, str] = {}
        for op in record.plan:
            op_id = str(op["op_id"])
            if op_id not in approved:
                continue
            if not bool(op.get("valid")):
                results.append(
                    {
                        "op_id": op_id,
                        "kind": op["kind"],
                        "summary": op.get("summary") or "",
                        "status": "skipped",
                        "message": op.get("error") or "该操作不可执行",
                    }
                )
                continue
            results.append(await self._execute(op, user, draft_ids))

        applied = sum(1 for item in results if item["status"] == "applied")
        status = STATUS_APPLIED if applied == len(results) else STATUS_PARTIAL
        ok = self._proposals.decide(
            proposal_id,
            status=status,
            decided_by=user.user_id,
            decided_at=moment,
            note=note,
            result=results,
        )
        if not ok:
            raise TeamAssistantError("提案状态已变化，请刷新后重试", status=409)
        refreshed = self._proposals.get(proposal_id)
        assert refreshed is not None
        return refreshed

    @staticmethod
    def _resolve_group_id(payload: dict[str, object], draft_ids: dict[str, str]) -> str:
        """取这条操作的分组 id；若是同一份提案里刚新建的组，从映射里补。"""
        group_id = str(payload.get("group_id") or "")
        if group_id:
            return group_id
        resolved = draft_ids.get(_normalize(str(payload.get("group_name") or "")), "")
        if not resolved:
            raise GroupError("对应的分组没有创建成功，无法继续", status=409)
        return resolved

    async def _execute(
        self, op: dict[str, object], user: UserRecord, draft_ids: dict[str, str]
    ) -> dict[str, object]:
        kind = str(op["kind"])
        payload = op.get("payload") or {}
        assert isinstance(payload, dict)
        base: dict[str, object] = {
            "op_id": str(op["op_id"]),
            "kind": kind,
            "summary": str(op.get("summary") or ""),
        }
        try:
            message = await self._run(kind, payload, user, draft_ids)
        except (GroupError, KnowledgeError, CollectionError) as exc:
            return {**base, "status": "failed", "message": exc.message}
        except Exception as exc:  # 兜底：单条失败不影响后续条目
            return {**base, "status": "failed", "message": f"执行失败：{exc}"}
        return {**base, "status": "applied", "message": message}

    async def _run(
        self,
        kind: str,
        payload: dict[str, object],
        user: UserRecord,
        draft_ids: dict[str, str],
    ) -> str:
        if kind == "create_group":
            group = self._groups.create(
                name=str(payload.get("name") or ""),
                description=str(payload.get("description") or ""),
                user=user,
            )
            draft_ids[_normalize(group.name)] = group.group_id
            return f"已创建分组「{group.name}」"

        if kind == "add_group_member":
            group_id = self._resolve_group_id(payload, draft_ids)
            member = self._groups.add_member(
                group_id,
                user_id=str(payload.get("user_id") or ""),
                role=str(payload.get("role") or ROLE_GROUP_MEMBER),
                actor=user,
            )
            return f"已加入分组（{ROLE_LABEL.get(member.role, member.role)}）"

        if kind == "set_group_role":
            group_id = self._resolve_group_id(payload, draft_ids)
            self._groups.set_role(
                group_id,
                user_id=str(payload.get("user_id") or ""),
                role=str(payload.get("role") or ROLE_GROUP_MEMBER),
                actor=user,
            )
            return "已调整组内角色"

        if kind == "remove_group_member":
            self._groups.remove_member(
                str(payload.get("group_id") or ""),
                user_id=str(payload.get("user_id") or ""),
                actor=user,
            )
            return "已移出分组"

        if kind == "share_kb":
            raw_caps = payload.get("caps") or {}
            assert isinstance(raw_caps, dict)
            caps = Caps.of(
                search=bool(raw_caps.get("search")),
                list=bool(raw_caps.get("list")),
                read=bool(raw_caps.get("read")),
                write=bool(raw_caps.get("write")),
            )
            share = await self._knowledge.create_share(
                str(payload.get("kb_id") or ""),
                subject_type=str(payload.get("subject_type") or SUBJECT_GROUP),
                subject_id=str(payload.get("subject_id") or ""),
                caps=caps,
                document_ids=None,
                reason="AI 提案执行",
                user=user,
            )
            state = "已生效" if share.is_active else "待审批"
            return f"已创建共享（{state}）"

        if kind == "create_collection":
            collection = self._collections.create(
                name=str(payload.get("name") or ""),
                description=str(payload.get("description") or ""),
                user=user,
            )
            kb_ids = payload.get("kb_ids") or []
            assert isinstance(kb_ids, list)
            added = 0
            for kb_id in kb_ids:
                try:
                    self._collections.add_kb(collection.collection_id, str(kb_id), user=user)
                    added += 1
                except CollectionError:
                    continue
            return f"已创建资料集「{collection.name}」（收录 {added} 个知识库）"

        raise TeamAssistantError(f"未知操作类型：{kind}", status=422)

    def reject(self, proposal_id: str, *, note: str, user: UserRecord) -> ProposalRecord:
        record = self._proposals.get(proposal_id)
        if record is None:
            raise TeamAssistantError("提案不存在", status=404)
        if record.actor_id != user.user_id and not user.is_admin:
            raise TeamAssistantError("这条提案不是你生成的，无权驳回", status=403)
        if not record.pending:
            raise TeamAssistantError("提案已经处理过，不能重复驳回", status=409)
        ok = self._proposals.decide(
            proposal_id,
            status=STATUS_REJECTED,
            decided_by=user.user_id,
            decided_at=_iso(_now()),
            note=note or "已驳回",
            result=[],
        )
        if not ok:
            raise TeamAssistantError("提案状态已变化，请刷新后重试", status=409)
        refreshed = self._proposals.get(proposal_id)
        assert refreshed is not None
        return refreshed

    # --- 查询 ---

    def list_proposals(self, user: UserRecord, *, limit: int = 20) -> list[ProposalRecord]:
        return self._proposals.list_for_actor(user.user_id, limit=limit)

    def get(self, proposal_id: str, user: UserRecord) -> ProposalRecord:
        record = self._proposals.get(proposal_id)
        if record is None:
            raise TeamAssistantError("提案不存在", status=404)
        if record.actor_id != user.user_id and not user.is_admin:
            raise TeamAssistantError("无权查看这条提案", status=403)
        return record

    @staticmethod
    def effective_status(record: ProposalRecord) -> str:
        return _effective_status(record)


__all__ = ["MAX_OPS", "PROPOSAL_TTL_MINUTES", "TeamAssistantError", "TeamAssistantService"]
