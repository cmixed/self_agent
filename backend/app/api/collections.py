"""资料集与权限矩阵接口。

资料集只聚合知识库、提供批量授权入口；权限判定仍只在 ``app.services.access``。
批量授权把一次请求展开成组内每个库的一条普通共享，沿用既有审批流。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_collection_service, get_current_user
from app.memory.users import UserRecord
from app.models.kb_schemas import (
    AddCollectionKbRequest,
    CollectionGrantRequest,
    CollectionGrantResponse,
    CollectionListResponse,
    CollectionOut,
    CreateCollectionRequest,
    GrantResult,
    PermissionMatrix,
    UpdateCollectionRequest,
)
from app.models.schemas import DocumentCaps
from app.services.access import Caps
from app.services.collection_service import CollectionError, CollectionService

router = APIRouter(prefix="/api/collections", tags=["collections"])
matrix_router = APIRouter(prefix="/api/access", tags=["access"])


def _http_error(exc: CollectionError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.message)


def _collection_out(row: dict[str, object]) -> CollectionOut:
    return CollectionOut(**row)  # type: ignore[arg-type]


@router.get("", response_model=CollectionListResponse)
async def list_collections(
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> CollectionListResponse:
    return CollectionListResponse(
        items=[_collection_out(row) for row in service.list_collections(user)]
    )


@router.post("", response_model=CollectionOut, status_code=status.HTTP_201_CREATED)
async def create_collection(
    payload: CreateCollectionRequest,
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> CollectionOut:
    try:
        record = service.create(name=payload.name, description=payload.description, user=user)
    except CollectionError as exc:
        raise _http_error(exc) from exc
    row = next(
        item
        for item in service.list_collections(user)
        if item["collection_id"] == record.collection_id
    )
    return _collection_out(row)


@router.patch("/{collection_id}", response_model=CollectionOut)
async def update_collection(
    collection_id: str,
    payload: UpdateCollectionRequest,
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> CollectionOut:
    try:
        service.update(
            collection_id,
            name=payload.name,
            description=payload.description,
            user=user,
        )
    except CollectionError as exc:
        raise _http_error(exc) from exc
    row = next(
        item for item in service.list_collections(user) if item["collection_id"] == collection_id
    )
    return _collection_out(row)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_collection(
    collection_id: str,
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> None:
    try:
        service.delete(collection_id, user=user)
    except CollectionError as exc:
        raise _http_error(exc) from exc


@router.post("/{collection_id}/kbs", response_model=CollectionOut)
async def add_collection_kb(
    collection_id: str,
    payload: AddCollectionKbRequest,
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> CollectionOut:
    try:
        service.add_kb(collection_id, payload.kb_id, user=user)
    except CollectionError as exc:
        raise _http_error(exc) from exc
    row = next(
        item for item in service.list_collections(user) if item["collection_id"] == collection_id
    )
    return _collection_out(row)


@router.delete("/{collection_id}/kbs/{kb_id}", response_model=CollectionOut)
async def remove_collection_kb(
    collection_id: str,
    kb_id: str,
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> CollectionOut:
    try:
        service.remove_kb(collection_id, kb_id, user=user)
    except CollectionError as exc:
        raise _http_error(exc) from exc
    row = next(
        item for item in service.list_collections(user) if item["collection_id"] == collection_id
    )
    return _collection_out(row)


@router.post("/{collection_id}/grant", response_model=CollectionGrantResponse)
async def grant_collection(
    collection_id: str,
    payload: CollectionGrantRequest,
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> CollectionGrantResponse:
    """对资料集授权：展开成组内每个库的一条共享，逐条返回成功 / 失败。"""
    caps = Caps.of(
        search=payload.caps.search,
        list=payload.caps.list,
        read=payload.caps.read,
        write=payload.caps.write,
    )
    if caps.is_empty:
        raise HTTPException(status_code=422, detail="至少要授予一项能力")
    try:
        rows = await service.grant(
            collection_id,
            subject_type=payload.subject_type,
            subject_id=payload.subject_id,
            caps=caps,
            reason=payload.reason,
            user=user,
        )
    except CollectionError as exc:
        raise _http_error(exc) from exc
    items = []
    for row in rows:
        raw_caps = row.get("caps")
        caps_model = DocumentCaps(**raw_caps) if raw_caps else None  # type: ignore[arg-type]
        items.append(
            GrantResult(
                kb_id=str(row["kb_id"]),
                share_id=str(row["share_id"]) if row.get("share_id") else None,
                status=str(row.get("status") or ""),
                caps=caps_model,
                error=str(row["error"]) if row.get("error") else None,
                error_status=(int(str(row["error_status"])) if row.get("error_status") else None),
            )
        )
    return CollectionGrantResponse(items=items)


@matrix_router.get("/matrix", response_model=PermissionMatrix)
async def permission_matrix(
    subject_id: str = Query(description="要查看的成员 user_id"),
    service: CollectionService = Depends(get_collection_service),
    user: UserRecord = Depends(get_current_user),
) -> PermissionMatrix:
    try:
        payload = await service.matrix(subject_id=subject_id, user=user)
    except CollectionError as exc:
        raise _http_error(exc) from exc
    return PermissionMatrix(**payload)  # type: ignore[arg-type]
