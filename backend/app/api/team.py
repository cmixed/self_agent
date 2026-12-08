"""团队待办汇总接口。

只回答一个问题：**当前用户有多少件团队待办**（待审批共享 + 待入组申请）。

存在的理由不是「给前端省一次请求」，而是让侧栏徽标不再依赖页面挂载：
徽标原来由团队页自己上报，用户从不打开团队页就永远看不到那个橙色数字。
计数必须由应用壳在启动时就能拿到，所以放在这里，按当前用户的可见范围结算。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user, get_group_service, get_knowledge_service
from app.memory.knowledge import SHARE_PENDING
from app.memory.users import UserRecord
from app.models.kb_schemas import TeamPendingSummary
from app.services.group_service import GroupService
from app.services.knowledge_service import KnowledgeService

router = APIRouter(prefix="/api/team", tags=["team"])


def _as_int(value: object) -> int:
    """分组行是 dict[str, object]，count 字段到手是 object，这里收敛成 int。"""
    return value if isinstance(value, int) else 0


@router.get("/pending-summary", response_model=TeamPendingSummary)
async def pending_summary(
    knowledge: KnowledgeService = Depends(get_knowledge_service),
    groups: GroupService = Depends(get_group_service),
    user: UserRecord = Depends(get_current_user),
) -> TeamPendingSummary:
    """待审批共享 + 待入组申请，两者都按当前用户能否处理来计。

    ``all_shares`` 对管理员返回全部、对成员退化为「与我相关」；入组申请只统计
    ``can_manage`` 的分组——计数要能直接对上用户点进去看到的条数，否则徽标就是
    一个点不掉的假数字。
    """
    shares = await knowledge.all_shares(user)
    pending_shares = sum(1 for item in shares if item.get("status") == SHARE_PENDING)

    rows = groups.list_groups(user)
    pending_members = sum(
        _as_int(row.get("pending_count")) for row in rows if row.get("can_manage")
    )

    return TeamPendingSummary(pending_shares=pending_shares, pending_group_members=pending_members)
