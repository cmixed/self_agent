"""团队操作提案接口：自然语言 → 方案 → 审批 → 执行。

刻意**不提供**「一句话直接执行」的入口：``plan`` 与 ``confirm`` 是两个请求，
中间必须有一次人的确认。这样 AI 永远只能提案，执行权留在 ``confirm`` 手里，
且执行时仍逐条回到 group / knowledge / collection service 走权限结算。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_current_user, get_team_assistant_service
from app.memory.team_assistant import STATUS_PENDING, ProposalRecord
from app.memory.users import UserRecord
from app.models.team_assistant_schemas import (
    ConfirmRequest,
    PlanRequest,
    ProposalListResponse,
    ProposalOpOut,
    ProposalOut,
)
from app.services.team_assistant_service import TeamAssistantError, TeamAssistantService

router = APIRouter(prefix="/api/team/assistant", tags=["team-assistant"])


def _http_error(exc: TeamAssistantError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.message)


def _op_out(raw: dict[str, object]) -> ProposalOpOut:
    # payload 是执行参数（含解析后的 id），不暴露给前端：审批人看的是变更本身
    visible = {key: value for key, value in raw.items() if key != "payload"}
    return ProposalOpOut(**visible)  # type: ignore[arg-type]


def _proposal_out(record: ProposalRecord, actor_name: str) -> ProposalOut:
    ops = [_op_out(op) for op in record.plan]
    return ProposalOut(
        proposal_id=record.proposal_id,
        actor_id=record.actor_id,
        actor_name=actor_name,
        instruction=record.instruction,
        summary=record.summary,
        status=TeamAssistantService.effective_status(record),
        ops=ops,
        results=record.result,
        note=record.note,
        created_at=record.created_at,
        expires_at=record.expires_at,
        executable_count=sum(1 for op in ops if op.valid),
    )


def _actor_name(user: UserRecord) -> str:
    return user.display_name or user.username or user.user_id


@router.post("/plan", response_model=ProposalOut)
async def create_plan(
    payload: PlanRequest,
    service: TeamAssistantService = Depends(get_team_assistant_service),
    user: UserRecord = Depends(get_current_user),
) -> ProposalOut:
    """把一句自然语言指令翻译成待审批的操作方案；此时**不执行**任何操作。"""
    try:
        record = await service.plan(payload.instruction, user=user, dry_run=payload.dry_run)
    except TeamAssistantError as exc:
        raise _http_error(exc) from exc
    return _proposal_out(record, _actor_name(user))


@router.post("/proposals/{proposal_id}/confirm", response_model=ProposalOut)
async def confirm_proposal(
    proposal_id: str,
    payload: ConfirmRequest,
    service: TeamAssistantService = Depends(get_team_assistant_service),
    user: UserRecord = Depends(get_current_user),
) -> ProposalOut:
    """执行被批准的操作；``approved_op_ids`` 为空数组等价于整体驳回。"""
    try:
        record = await service.confirm(
            proposal_id,
            approved_op_ids=payload.approved_op_ids,
            note=payload.note,
            user=user,
        )
    except TeamAssistantError as exc:
        raise _http_error(exc) from exc
    return _proposal_out(record, _actor_name(user))


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalOut)
async def reject_proposal(
    proposal_id: str,
    payload: ConfirmRequest,
    service: TeamAssistantService = Depends(get_team_assistant_service),
    user: UserRecord = Depends(get_current_user),
) -> ProposalOut:
    """驳回整条提案（不执行任何操作）。"""
    try:
        record = service.reject(proposal_id, note=payload.note, user=user)
    except TeamAssistantError as exc:
        raise _http_error(exc) from exc
    return _proposal_out(record, _actor_name(user))


@router.get("/proposals", response_model=ProposalListResponse)
async def list_proposals(
    limit: int = Query(default=20, ge=1, le=50),
    service: TeamAssistantService = Depends(get_team_assistant_service),
    user: UserRecord = Depends(get_current_user),
) -> ProposalListResponse:
    records = service.list_proposals(user, limit=limit)
    items = [_proposal_out(record, _actor_name(user)) for record in records]
    return ProposalListResponse(
        items=items,
        pending_count=sum(1 for item in items if item.status == STATUS_PENDING),
    )


@router.get("/proposals/{proposal_id}", response_model=ProposalOut)
async def get_proposal(
    proposal_id: str,
    service: TeamAssistantService = Depends(get_team_assistant_service),
    user: UserRecord = Depends(get_current_user),
) -> ProposalOut:
    try:
        record = service.get(proposal_id, user)
    except TeamAssistantError as exc:
        raise _http_error(exc) from exc
    return _proposal_out(record, _actor_name(user))
