"""MCP 令牌管理（需登录）：成员管自己的，管理员可替任一成员签发。

明文令牌只在创建响应里出现一次；外部 AI 客户端通过 ``MCP_TOKEN`` 环境变量使用。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.deps import build_mcp_token_service, get_current_user
from app.memory.users import UserRecord
from app.models.public_schemas import (
    McpTokenCreated,
    McpTokenCreateRequest,
    McpTokenListResponse,
    McpTokenOut,
)
from app.services.mcp_token_service import McpTokenError

router = APIRouter(prefix="/api/mcp-tokens", tags=["mcp-tokens"])


def _to_out(record) -> McpTokenOut:
    return McpTokenOut(
        token_id=record.token_id,
        user_id=record.user_id,
        label=record.label,
        scopes=list(record.scopes),
        created_at=record.created_at,
        last_used_at=record.last_used_at,
        revoked_at=record.revoked_at,
    )


@router.get("", response_model=McpTokenListResponse)
async def list_mcp_tokens(
    user_id: str | None = Query(default=None),
    user: UserRecord = Depends(get_current_user),
) -> McpTokenListResponse:
    records = build_mcp_token_service().list_tokens(
        user_id=user.user_id, is_admin=user.is_admin, target_user_id=user_id
    )
    return McpTokenListResponse(items=[_to_out(record) for record in records])


@router.post("", response_model=McpTokenCreated, status_code=status.HTTP_201_CREATED)
async def create_mcp_token(
    payload: McpTokenCreateRequest,
    user: UserRecord = Depends(get_current_user),
) -> McpTokenCreated:
    target = payload.user_id or user.user_id
    try:
        record, raw = build_mcp_token_service().issue(
            user_id=target,
            label=payload.label,
            scopes=tuple(payload.scopes),
            actor=user,
        )
    except McpTokenError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from exc
    return McpTokenCreated(**_to_out(record).model_dump(), token=raw)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_mcp_token(
    token_id: str,
    user: UserRecord = Depends(get_current_user),
) -> Response:
    try:
        build_mcp_token_service().revoke(token_id, actor=user)
    except McpTokenError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
