"""任务接口。

- ``POST /api/tasks``：同步执行 Agent Graph 并返回完整结果（结果持久化到 SQLite）。
- ``POST /api/tasks/stream``：以 SSE 推送执行进度（AGENTS.md §19）。
- ``GET /api/tasks/{task_id}``：查询已保存的任务记录（AGENTS.md §18）。
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Collection
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.deps import (
    get_category_service,
    get_checkpoint_store,
    get_current_user,
    get_document_service,
    get_memory_service,
    get_output_mode_resolver,
    get_task_registry,
    get_task_repository,
    get_task_service,
    get_user_id,
)
from app.core.checkpoint import CheckpointStore
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.task_registry import TaskRegistry
from app.memory.repository import TaskRepository
from app.memory.selection import select_memories
from app.memory.signals import memory_signal
from app.memory.users import UserRecord
from app.models.schemas import (
    CancelTaskResponse,
    OutputMode,
    TaskDeleteRequest,
    TaskDeleteResponse,
    TaskDetailResponse,
    TaskListResponse,
    TaskRequest,
    TaskResponse,
    TaskScope,
    TaskStateResponse,
    TaskSummaryOut,
)
from app.models.state import RetrievalMode, RetrievalScope
from app.services.category_service import CategoryService
from app.services.document_service import DocumentService
from app.services.memory_service import MemoryService
from app.services.output_mode_service import OutputModeResolver
from app.services.task_service import TaskService, task_result
from app.services.verbatim_service import (
    VerbatimDocumentNotFoundError,
    VerbatimDocumentTooLargeError,
    VerbatimError,
    VerbatimNoDocumentError,
    VerbatimUnavailableError,
)

router = APIRouter(prefix="/api", tags=["tasks"])


async def _resolve_retrieval(
    scope: TaskScope | None,
    categories: CategoryService,
    mode: RetrievalMode | None,
    *,
    visible_ids: set[str] | None = None,
) -> tuple[RetrievalMode, RetrievalScope | None]:
    """解析检索模式与范围。

    - ``none``：不检索，忽略 scope；
    - ``all``：整个知识库，scope 为 None；
    - ``selected``：把类别 ∪ 单文档解析为**冻结的** document_id 列表；必须至少
      覆盖 1 篇文档，否则返回 409，绝不静默退化为「全部」。

    ``mode`` 缺省时兼容旧客户端：scope 非空按 selected，否则 all。

    ``visible_ids`` 是当前成员可检索的文档集合（None 表示不设限，如管理员）：
    - all → 冻结为该成员的可见集合（成员不再有机会检索到别人的私有文档）；
    - selected → 与用户选择取交集，交集为空直接 409，绝不静默放开。
    """
    category_ids = list(dict.fromkeys(scope.category_ids)) if scope else []
    document_ids = list(dict.fromkeys(scope.document_ids)) if scope else []
    has_scope = bool(category_ids or document_ids)
    effective: RetrievalMode = mode or ("selected" if has_scope else "all")

    if effective == "none":
        return "none", None

    if effective == "all":
        if visible_ids is None:
            return "all", None
        if not visible_ids:
            # 该成员没有任何可访问文档：确实没东西可检索，按「不检索」执行。
            # 这里不能报 409——新人首次使用、或只想问概念问题时会直接被挡住。
            # 也不能退化回「不过滤」，否则会检索到别人的私有文档。
            logger.info(
                "成员无可访问文档，本次按不检索执行",
                extra={"event": "retrieval_no_visible_documents", "status": "ok"},
            )
            return "none", None
        return "selected", {
            "document_ids": sorted(visible_ids),
            "category_ids": [],
            "selected_document_ids": [],
            "label": f"全部可访问文档（{len(visible_ids)} 篇）",
        }

    if not has_scope:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="选择「指定范围」时至少需要选择 1 个类别或文档",
        )

    resolved = await categories.resolve_scope(category_ids=category_ids, document_ids=document_ids)
    if visible_ids is not None:
        resolved = [item for item in resolved if item in visible_ids]
    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="所选知识库范围里没有任何文档，请重新选择或改用全部知识库",
        )
    labels: list[str] = []
    if category_ids:
        known = {item.category_id: item.name for item in await categories.list_categories()}
        labels.extend(known[item] for item in category_ids if item in known)
        labels.append(f"{len(category_ids)} 个类别")
    if document_ids:
        labels.append(f"{len(document_ids)} 个文档")
    return "selected", {
        "document_ids": resolved,
        "category_ids": category_ids,
        "selected_document_ids": document_ids,
        "label": " + ".join(labels),
    }


logger = get_logger(__name__)


async def _resolve_output_mode(
    payload: TaskRequest,
    resolver: OutputModeResolver,
    *,
    retrieval_mode: RetrievalMode,
    retrieval_scope: RetrievalScope | None,
    visible_ids: Collection[str],
) -> tuple[OutputMode, dict[str, object]]:
    """把请求里的输出方式解析成可执行的具体模式。

    - 非 ``auto``：原样返回，不带补充字段；
    - ``auto``：交给模型判一次，并把「请求是自动 + 判定理由 + 判定来源」写进 profile，
      前端据此解释这次为什么走了另一条路径。

    「有没有文档可输出」在判定前先看一眼：范围里一篇都没有时原文输出必然失败，
    没必要让模型判成 verbatim 再让任务死在 409 上。
    """
    if payload.output_mode != "auto":
        return payload.output_mode, {}

    scope_ids = list((retrieval_scope or {}).get("document_ids") or [])
    has_documents = bool(scope_ids) if retrieval_scope is not None else bool(visible_ids)
    decision = await resolver.decide(
        payload.query,
        retrieval_mode=retrieval_mode,
        has_documents=has_documents,
    )
    logger.info(
        "输出方式自动判定",
        extra={
            "event": "output_mode_decided",
            "status": "ok",
            "mode": decision.mode,
            "source": decision.source,
        },
    )
    return (
        decision.mode,
        {
            "output_mode": decision.mode,
            "output_mode_requested": "auto",
            "output_mode_reason": decision.reason,
            "output_mode_source": decision.source,
        },
    )


def _guard_verbatim(
    *,
    retrieval_mode: RetrievalMode,
    retrieval_scope: RetrievalScope | None,
    document_id: str | None,
) -> None:
    """直接原文输出的请求校验（在启动任务之前失败，避免留下失败记录）。"""
    if retrieval_mode == "none":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="直接输出知识库原文必须启用知识库检索，不能选择「不检索」",
        )
    if document_id and retrieval_scope is not None:
        allowed = set(retrieval_scope.get("document_ids") or [])
        if document_id not in allowed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="指定的文档不在当前检索范围内，请重新选择",
            )


def _verbatim_http_error(exc: VerbatimError) -> HTTPException:
    """原文输出异常 → 可读 HTTP 错误（不泄露内部堆栈）。"""
    if isinstance(exc, VerbatimDocumentNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, VerbatimDocumentTooLargeError):
        return HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        )
    if isinstance(exc, (VerbatimNoDocumentError, VerbatimUnavailableError)):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _memory_trigger(query: str, result: dict[str, Any]) -> str | None:
    """判断本次结果是否触发长期记忆提取，并返回可回显的触发原因。

    - ``verbatim``：不提取（用户只要原文）；
    - ``longform``：总是提取（沿用原有行为）；
    - 其他模式：只有 query 出现明确长期信号时才提取，避免短问答多一次调用。
    """
    if result.get("output_mode") == "verbatim":
        return None
    if str(result.get("mode") or "") == "longform":
        return "longform"
    marker = memory_signal(query)
    return f"signal:{marker}" if marker else None


def _should_extract_memories(query: str, result: dict[str, Any]) -> bool:
    """轻量 gate：供事件流在真正调用模型前决定是否提示「整理记忆」。"""
    return bool(get_settings().memory_auto_extract) and _memory_trigger(query, result) is not None


async def _maybe_extract_memories(
    memory_service: MemoryService,
    user_id: str,
    *,
    query: str,
    result: dict[str, Any],
    task_id: str,
) -> dict[str, Any] | None:
    """提取长期记忆（best-effort），返回可回显的写入摘要。

    - longform 总是提取；
    - brief / direct 只在 query 命中明确长期信号时提取；
    - 原文输出不提取；
    - 超过 ``memory_extract_timeout_seconds`` 只记日志，绝不影响任务结果。
    """
    if not get_settings().memory_auto_extract:
        return None
    trigger = _memory_trigger(query, result)
    if trigger is None:
        return None

    settings = get_settings()
    try:
        summary = await asyncio.wait_for(
            memory_service.extract_from_task(
                user_id,
                query=query,
                result=result,
                task_id=task_id,
                trigger=trigger,
            ),
            timeout=settings.memory_extract_timeout_seconds,
        )
    except TimeoutError:
        logger.warning(
            "长期记忆提取超时（忽略）",
            extra={
                "task_id": task_id,
                "event": "memory_extraction_timeout",
                "status": "warning",
            },
        )
        return None
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception(
            "长期记忆提取出现未预期错误（忽略）",
            extra={
                "task_id": task_id,
                "event": "memory_extraction_failed",
                "status": "error",
            },
        )
        return None
    return dict(summary) if summary is not None else None


@router.post("/tasks", response_model=TaskResponse)
async def create_task(
    request: Request,
    payload: TaskRequest,
    service: TaskService = Depends(get_task_service),
    categories: CategoryService = Depends(get_category_service),
    memory_service: MemoryService = Depends(get_memory_service),
    repository: TaskRepository = Depends(get_task_repository),
    resolver: OutputModeResolver = Depends(get_output_mode_resolver),
    user_id: str = Depends(get_user_id),
    user: UserRecord = Depends(get_current_user),
    documents: DocumentService = Depends(get_document_service),
) -> TaskResponse:
    visible_ids = await documents.visible_document_ids(user_id=user.user_id, is_admin=user.is_admin)
    retrieval_mode, retrieval_scope = await _resolve_retrieval(
        payload.scope, categories, payload.retrieval_mode, visible_ids=visible_ids
    )

    # 先生成 task_id 并写入 request.state：失败时错误响应也会带上它，
    # 便于前端通过 GET /api/tasks/{id} 查询失败记录。
    task_id = str(uuid4())
    request.state.task_id = task_id

    # 「自动」先判定再分派：两条路径在建任务前就分岔，没有中途切换的可能。
    output_mode, profile_extra = await _resolve_output_mode(
        payload,
        resolver,
        retrieval_mode=retrieval_mode,
        retrieval_scope=retrieval_scope,
        visible_ids=visible_ids,
    )

    # 直接输出原文是确定性能力，不进入 Agent Graph，也不提取长期记忆。
    if output_mode == "verbatim":
        _guard_verbatim(
            retrieval_mode=retrieval_mode,
            retrieval_scope=retrieval_scope,
            document_id=payload.verbatim_document_id,
        )
        try:
            state = await service.run_verbatim(
                payload.query,
                document_id=payload.verbatim_document_id,
                task_id=task_id,
                user_id=user_id,
                retrieval_scope=retrieval_scope,
                retrieval_mode=retrieval_mode,
                profile_extra=profile_extra,
            )
        except VerbatimError as exc:
            raise _verbatim_http_error(exc) from exc
        result = task_result(state, max_retries=service.max_retries, usage=service.last_usage)
        return TaskResponse.model_validate(result)

    # 长期偏好 + 本次请求覆盖（请求优先）；长期记忆只作背景，不参与覆盖
    stored, memory_records = await memory_service.get_profile(user_id)
    preferences = {**stored, **(payload.user_preferences or {})}
    user_memories = select_memories(memory_records, query=payload.query)

    state = await service.run(
        payload.query,
        user_preferences=preferences,
        user_memories=user_memories,
        task_id=task_id,
        user_id=user_id,
        retrieval_scope=retrieval_scope,
        retrieval_mode=retrieval_mode,
        depth=payload.depth,
        use_skills=payload.use_skills,
        profile_extra=profile_extra,
    )
    result = task_result(state, max_retries=service.max_retries, usage=service.last_usage)
    memory_updates = await _maybe_extract_memories(
        memory_service, user_id, query=payload.query, result=result, task_id=task_id
    )
    if memory_updates:
        result["memory_updates"] = memory_updates
        # 记忆提取发生在 _finish_run 之后：补写 result_json，刷新详情仍能看到。
        with contextlib.suppress(Exception):
            await repository.update_result(task_id=task_id, result=result)
    return TaskResponse.model_validate(result)


def _to_summary(record: Any, *, registry: TaskRegistry | None = None) -> TaskSummaryOut:
    result = record.result or {}
    summary = TaskSummaryOut(
        task_id=record.task_id,
        query=record.query,
        status=record.status,
        mode=result.get("mode"),
        output_mode=record.output_mode,
        created_at=record.created_at,
        finished_at=record.finished_at,
        error_type=record.error_type,
        retry_count=int(result.get("retry_count") or 0),
        failed_chapters=list(result.get("failed_chapters") or []),
    )
    # 运行中任务附带最近一次事件（顶栏胶囊显示阶段；§19 事件名 + 可读消息）
    if record.status == "running" and registry is not None:
        last = registry.last_event(record.task_id)
        if last is not None:
            summary.stage = str(last.get("event") or "") or None
            summary.message = str(last.get("message") or "") or None
    return summary


@router.get("/tasks", response_model=TaskListResponse)
async def list_tasks(
    limit: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    output_mode: OutputMode | None = Query(default=None),
    registry: TaskRegistry = Depends(get_task_registry),
    repository: TaskRepository = Depends(get_task_repository),
    user_id: str = Depends(get_user_id),
) -> TaskListResponse:
    """按用户列出任务记录（最新在前），供前端任务历史页 / 运行中胶囊使用。

    ``output_mode`` 用于把「生成内容」与「直接输出原文」的历史分开；不传则
    返回两种模式（顶栏胶囊需要看到所有运行中任务）。
    """
    records = await repository.list_tasks(
        user_id=user_id, limit=limit, status=status, output_mode=output_mode
    )
    return TaskListResponse(tasks=[_to_summary(record, registry=registry) for record in records])


@router.post("/tasks/delete", response_model=TaskDeleteResponse)
async def delete_tasks(
    payload: TaskDeleteRequest,
    registry: TaskRegistry = Depends(get_task_registry),
    checkpoints: CheckpointStore | None = Depends(get_checkpoint_store),
    repository: TaskRepository = Depends(get_task_repository),
    user_id: str = Depends(get_user_id),
) -> TaskDeleteResponse:
    """批量删除历史任务（硬删除，不可恢复）。

    运行中的任务跳过：执行线程仍在写 ``task_runs``，硬删会让后续写入落空，
    前端需要先「取消」再删。任务正文、运行记录、Agent 检查点一起清理；
    由该任务提取的长期记忆保留（那是学到的东西），只断开来源引用。
    """
    requested = list(dict.fromkeys(payload.task_ids))
    # 进程内注册表最权威（刚启动、库里的 status 还没来得及改的运行也认）；
    # 其余交给仓储按库里的状态判定。
    in_flight = [task_id for task_id in requested if registry.is_running(task_id)]
    in_flight_set = set(in_flight)
    outcome = await repository.delete_tasks(
        user_id=user_id, task_ids=[task_id for task_id in requested if task_id not in in_flight_set]
    )
    running = [
        task_id
        for task_id in requested
        if task_id in in_flight_set or task_id in set(outcome.running)
    ]
    if outcome.deleted and checkpoints is not None:
        await checkpoints.delete_threads(outcome.deleted)
    logger.info(
        "删除历史任务",
        extra={
            "event": "tasks_deleted",
            "user_id": user_id,
            "requested": len(requested),
            "deleted": len(outcome.deleted),
            "running": len(running),
            "status": "ok",
        },
    )
    return TaskDeleteResponse(deleted=outcome.deleted, running=running, missing=outcome.missing)


def _resumable(status_value: str, snapshot: dict | None) -> bool:
    """是否可以从断点继续：未完成的中断任务 + 存在未完成的检查点。"""
    if status_value not in {"failed", "cancelled"} or snapshot is None:
        return False
    if snapshot.get("is_complete"):
        return False
    return snapshot.get("task_status") != "completed"


@router.get("/tasks/{task_id}", response_model=TaskDetailResponse)
async def get_task(
    task_id: str,
    repository: TaskRepository = Depends(get_task_repository),
    store: CheckpointStore | None = Depends(get_checkpoint_store),
) -> TaskDetailResponse:
    record = await repository.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    snapshot = await store.snapshot(task_id) if store is not None else None
    attempts = await repository.list_attempts(task_id)
    payload = dict(record.result or {})
    payload.update(
        {
            "task_id": record.task_id,
            "status": record.status,
            "user_id": record.user_id,
            "query": record.query,
            "created_at": record.created_at,
            "finished_at": record.finished_at,
            "error_type": record.error_type,
            "running": record.status == "running",
            "resumable": _resumable(record.status, snapshot),
            "attempts": [
                {
                    "attempt_no": item.attempt_no,
                    "status": item.status,
                    "started_at": item.started_at,
                    "finished_at": item.finished_at,
                    "error_type": item.error_type,
                    "retry_count": item.retry_count,
                }
                for item in attempts
            ],
        }
    )
    return TaskDetailResponse.model_validate(payload)


@router.get("/tasks/{task_id}/state", response_model=TaskStateResponse)
async def get_task_state(
    task_id: str,
    store: CheckpointStore | None = Depends(get_checkpoint_store),
) -> TaskStateResponse:
    """读取该任务最近的 Agent checkpoint 状态摘要（AGENTS.md §17 的结构化状态）。

    只返回结构化进度，不返回模型消息或隐藏推理过程。
    """
    saver = store.saver if store is not None else None
    if saver is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Checkpoint 未启用"
        )

    checkpoint_tuple = await saver.aget_tuple({"configurable": {"thread_id": task_id}})
    if checkpoint_tuple is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="没有找到该任务的 checkpoint"
        )

    checkpoint = checkpoint_tuple.checkpoint or {}
    values = checkpoint.get("channel_values") or {}
    return TaskStateResponse(
        task_id=task_id,
        checkpoint_id=checkpoint.get("id"),
        status=values.get("task_status"),
        current_step=values.get("current_step"),
        is_complete=bool(values.get("is_complete")),
        retry_count=int(values.get("retry_count") or 0),
        outline=[str(section.get("title", "")) for section in values.get("outline") or []],
        chapters_written=len([s for s in values.get("sections") or [] if s.get("content")]),
        sources_count=len(values.get("retrieved_documents") or []),
    )


@router.post("/tasks/{task_id}/cancel", response_model=CancelTaskResponse)
async def cancel_task(
    task_id: str,
    registry: TaskRegistry = Depends(get_task_registry),
) -> CancelTaskResponse:
    """取消正在运行的任务（会同时中断进行中的模型调用）。

    说明：运行状态保存在进程内存中，因此仅对**本进程**正在执行的任务有效；
    已完成 / 已取消 / 不存在的任务返回 404。
    """
    if not registry.cancel(task_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不在运行中（可能已完成、已取消或不存在）",
        )

    logger.info(
        "收到取消请求",
        extra={"task_id": task_id, "event": "task_cancel_requested", "status": "ok"},
    )
    return CancelTaskResponse(task_id=task_id, status="cancelling")


def _sse(event: dict[str, Any]) -> str:
    """把一条 §19 事件编码为 SSE 帧。"""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


async def _drive_task(
    registry: TaskRegistry,
    task_id: str,
    events: AsyncIterator[dict[str, Any]],
    repository: TaskRepository,
    *,
    on_complete: Callable[[dict[str, Any]], Awaitable[dict[str, Any] | None]] | None = None,
    should_complete: Callable[[dict[str, Any]], bool] | None = None,
) -> None:
    """后台驱动一次任务执行：把事件写入通道，与浏览器连接解耦。

    客户端断开（刷新页面）只会取消 SSE 订阅者，不会取消这里的执行；
    前端重新 ``GET /tasks/{id}/stream`` 即可从缓冲区完整回放。

    ``task_completed`` 立即推送，保证任务结束不被长期记忆提取拖慢；提取是
    终态之后的 best-effort 副作用，结果通过 ``memory_updated`` 事件补发。
    """
    completed: dict[str, Any] = {}
    try:
        async for event in events:
            if event.get("event") == "task_completed" and event.get("result"):
                completed.update(event["result"])
            await registry.publish(task_id, event)
    except asyncio.CancelledError:
        # TaskService 已把运行记录落库为 cancelled；这里补发终态事件，
        # 让正在观察的前端（以及之后回放的订阅者）也能看到取消结论。
        logger.info(
            "任务已终止，补发终态事件",
            extra={"task_id": task_id, "event": "task_cancelled", "status": "cancelled"},
        )
        await registry.publish(
            task_id,
            {
                "task_id": task_id,
                "event": "task_cancelled",
                "status": "cancelled",
                "message": "任务已被终止",
                "error_type": "task_cancelled",
            },
        )
        raise
    except Exception:
        # TaskService 内部已把可预期错误转为 task_failed 事件；
        # 这里兜底真正的意外异常，保证通道一定以终态关闭。
        logger.exception(
            "任务执行出现未预期错误",
            extra={"task_id": task_id, "event": "task_failed", "status": "error"},
        )
        with contextlib.suppress(Exception):
            await repository.fail_run(task_id=task_id, error_type="internal_error")
        await registry.publish(
            task_id,
            {
                "task_id": task_id,
                "event": "task_failed",
                "status": "error",
                "message": "任务执行出现内部错误，请查看后端日志",
                "error_type": "internal_error",
            },
        )
    finally:
        try:
            if (
                completed
                and on_complete is not None
                and (should_complete is None or should_complete(completed))
            ):
                await registry.publish(
                    task_id,
                    {
                        "task_id": task_id,
                        "event": "memory_started",
                        "status": "running",
                        "message": "正在整理长期记忆…",
                    },
                )
                updates: dict[str, Any] | None = None
                with contextlib.suppress(Exception):
                    updates = await on_complete(completed)
                if updates:
                    completed = {**completed, "memory_updates": updates}
                    with contextlib.suppress(Exception):
                        await repository.update_result(task_id=task_id, result=completed)
                    await registry.publish(
                        task_id,
                        {
                            "task_id": task_id,
                            "event": "memory_updated",
                            "status": "ok",
                            "message": "已更新长期记忆",
                            "memory_updates": updates,
                        },
                    )
        finally:
            await registry.close(task_id)


async def _subscribe(registry: TaskRegistry, task_id: str) -> AsyncIterator[str]:
    """订阅任务事件通道：回放缓冲区 + 跟随实时事件，直到任务终态。"""
    channel = registry.ensure_channel(task_id)
    async for event in channel.follow():
        yield _sse(event)


@router.post("/tasks/stream")
async def stream_task(
    request: Request,
    payload: TaskRequest,
    service: TaskService = Depends(get_task_service),
    categories: CategoryService = Depends(get_category_service),
    memory_service: MemoryService = Depends(get_memory_service),
    repository: TaskRepository = Depends(get_task_repository),
    registry: TaskRegistry = Depends(get_task_registry),
    resolver: OutputModeResolver = Depends(get_output_mode_resolver),
    user_id: str = Depends(get_user_id),
    user: UserRecord = Depends(get_current_user),
    documents: DocumentService = Depends(get_document_service),
) -> StreamingResponse:
    """以 SSE 推送 Agent 执行进度。

    执行在后台任务里进行：前端刷新 / 断开只影响订阅，不影响任务本身
    （AGENTS.md §19）。
    """
    task_id = str(uuid4())
    request.state.task_id = task_id

    visible_ids = await documents.visible_document_ids(user_id=user.user_id, is_admin=user.is_admin)
    retrieval_mode, retrieval_scope = await _resolve_retrieval(
        payload.scope, categories, payload.retrieval_mode, visible_ids=visible_ids
    )

    output_mode, profile_extra = await _resolve_output_mode(
        payload,
        resolver,
        retrieval_mode=retrieval_mode,
        retrieval_scope=retrieval_scope,
        visible_ids=visible_ids,
    )

    # 直接输出原文：只推送「查找文档 → 读取原文」，不进入 Agent Graph。
    if output_mode == "verbatim":
        _guard_verbatim(
            retrieval_mode=retrieval_mode,
            retrieval_scope=retrieval_scope,
            document_id=payload.verbatim_document_id,
        )

        async def verbatim_runner() -> None:
            await _drive_task(
                registry,
                task_id,
                service.stream_verbatim(
                    payload.query,
                    document_id=payload.verbatim_document_id,
                    task_id=task_id,
                    user_id=user_id,
                    retrieval_scope=retrieval_scope,
                    retrieval_mode=retrieval_mode,
                    profile_extra=profile_extra,
                ),
                repository,
            )

        registry.start(task_id, verbatim_runner())
        return _stream_response(_subscribe(registry, task_id))

    stored, memory_records = await memory_service.get_profile(user_id)
    preferences = {**stored, **(payload.user_preferences or {})}
    user_memories = select_memories(memory_records, query=payload.query)

    async def runner() -> None:
        await _drive_task(
            registry,
            task_id,
            service.stream(
                payload.query,
                user_preferences=preferences,
                user_memories=user_memories,
                task_id=task_id,
                user_id=user_id,
                retrieval_scope=retrieval_scope,
                retrieval_mode=retrieval_mode,
                depth=payload.depth,
                use_skills=payload.use_skills,
                profile_extra=profile_extra,
            ),
            repository,
            on_complete=lambda result: _maybe_extract_memories(
                memory_service, user_id, query=payload.query, result=result, task_id=task_id
            ),
            should_complete=lambda result: _should_extract_memories(payload.query, result),
        )

    registry.start(task_id, runner())

    return _stream_response(_subscribe(registry, task_id))


def _stream_response(source: AsyncIterator[str]) -> StreamingResponse:
    """SSE 响应的公共头。"""
    return StreamingResponse(
        source,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/tasks/{task_id}/resume")
async def resume_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
    repository: TaskRepository = Depends(get_task_repository),
    store: CheckpointStore | None = Depends(get_checkpoint_store),
    memory_service: MemoryService = Depends(get_memory_service),
    registry: TaskRegistry = Depends(get_task_registry),
    user_id: str = Depends(get_user_id),
) -> StreamingResponse:
    """从断点继续执行被中断（失败/取消）的任务，SSE 协议与 /tasks/stream 一致。

    与「重新生成」的区别：这里复用同一 task_id 与 checkpoint，已完成的步骤
    不会重跑；没有可用检查点时返回 409，前端应改用重新生成。
    """
    record = await repository.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if record.status == "running":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="任务正在运行中")

    snapshot = await store.snapshot(task_id) if store is not None else None
    if not _resumable(record.status, snapshot):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该任务没有可恢复的检查点，请使用「重新生成」",
        )

    stored = await memory_service.get_preferences(user_id)

    async def runner() -> None:
        await _drive_task(
            registry,
            task_id,
            service.resume(task_id, user_preferences=stored, user_id=user_id),
            repository,
            on_complete=lambda result: _maybe_extract_memories(
                memory_service, user_id, query=record.query, result=result, task_id=task_id
            ),
            should_complete=lambda result: _should_extract_memories(record.query, result),
        )

    registry.start(task_id, runner())

    return _stream_response(_subscribe(registry, task_id))


@router.post("/tasks/{task_id}/rerun")
async def rerun_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
    categories: CategoryService = Depends(get_category_service),
    repository: TaskRepository = Depends(get_task_repository),
    memory_service: MemoryService = Depends(get_memory_service),
    registry: TaskRegistry = Depends(get_task_registry),
    user_id: str = Depends(get_user_id),
    user: UserRecord = Depends(get_current_user),
    documents: DocumentService = Depends(get_document_service),
) -> StreamingResponse:
    """用同一 query **重新生成**：新建一次运行（新 task_id），原任务记录保持不变。

    这样「换模型/修好密钥后再试」的结果可以与原任务并列对比，不会覆盖历史。
    """
    record = await repository.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if record.status == "running":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="任务正在运行中")

    new_task_id = str(uuid4())
    stored, memory_records = await memory_service.get_profile(user_id)
    user_memories = select_memories(memory_records, query=record.query)

    previous = record.result or {}
    previous_scope = previous.get("scope") or {}
    stored_retrieval_mode = previous.get("retrieval_mode")
    # 结果的 scope 里存的是**用户原始选择**（category_ids / selected_document_ids）；
    # 按「全部知识库」跑出来的结果会被冻结成 retrieval_mode=selected + 空选择 +
    # 解析后的 document_ids，因此不能只看 retrieval_mode，要按原始选择还原请求。
    original_scope = TaskScope(
        category_ids=list(previous_scope.get("category_ids") or []),
        document_ids=list(previous_scope.get("selected_document_ids") or []),
    )
    has_original_selection = bool(original_scope.category_ids or original_scope.document_ids)
    if stored_retrieval_mode == "none":
        requested_mode: RetrievalMode = "none"
    elif stored_retrieval_mode == "selected" and has_original_selection:
        requested_mode = "selected"
    elif stored_retrieval_mode == "all":
        requested_mode = "all"
    elif stored_retrieval_mode not in ("all", "selected", "none") and has_original_selection:
        # 旧记录没写 retrieval_mode：按原始选择推断
        requested_mode = "selected"
    else:
        # 空选择的 selected（或旧记录缺字段）= 当初按「全部知识库」执行
        requested_mode = "all"

    # 重跑按原任务的范围**重新解析**：类别里新增的文档会被纳入（新一次运行），
    # 且与普通任务流一样冻结为当前成员可见的文档集合
    rerun_visible = await documents.visible_document_ids(
        user_id=user.user_id, is_admin=user.is_admin
    )
    rerun_retrieval_mode, rerun_scope = await _resolve_retrieval(
        original_scope if has_original_selection else None,
        categories,
        requested_mode,
        visible_ids=rerun_visible,
    )

    previous_mode = previous.get("mode")
    rerun_depth = previous_mode if previous_mode in {"brief", "longform"} else "auto"

    # 直接输出原文的重跑：沿用上次选中的文档（为空则重新自动选择）。
    if previous.get("output_mode") == "verbatim":
        verbatim_info = previous.get("verbatim") or {}
        rerun_document_id = str(verbatim_info.get("document_id") or "") or None
        if rerun_document_id and rerun_scope is not None:
            allowed = set(rerun_scope.get("document_ids") or [])
            if rerun_document_id not in allowed:
                rerun_document_id = None

        async def rerun_verbatim_events() -> AsyncIterator[dict[str, Any]]:
            async for event in service.stream_verbatim(
                record.query,
                document_id=rerun_document_id,
                task_id=new_task_id,
                user_id=user_id,
                retrieval_scope=rerun_scope,
                retrieval_mode=rerun_retrieval_mode,
            ):
                if event.get("event") == "task_started":
                    event = {**event, "rerun_of": task_id}
                yield event

        async def verbatim_runner() -> None:
            await _drive_task(registry, new_task_id, rerun_verbatim_events(), repository)

        registry.start(new_task_id, verbatim_runner())
        return _stream_response(_subscribe(registry, new_task_id))

    async def rerun_events() -> AsyncIterator[dict[str, Any]]:
        async for event in service.stream(
            record.query,
            user_preferences=stored,
            user_memories=user_memories,
            task_id=new_task_id,
            user_id=user_id,
            retrieval_scope=rerun_scope,
            retrieval_mode=rerun_retrieval_mode,
            depth=rerun_depth,
            use_skills=bool((previous.get("profile") or {}).get("allow_skills")),
        ):
            # 让前端知道这是一次重新生成（并指向原任务）
            if event.get("event") == "task_started":
                event = {**event, "rerun_of": task_id}
            yield event

    async def runner() -> None:
        await _drive_task(
            registry,
            new_task_id,
            rerun_events(),
            repository,
            on_complete=lambda result: _maybe_extract_memories(
                memory_service, user_id, query=record.query, result=result, task_id=new_task_id
            ),
            should_complete=lambda result: _should_extract_memories(record.query, result),
        )

    registry.start(new_task_id, runner())

    return _stream_response(_subscribe(registry, new_task_id))


@router.get("/tasks/{task_id}/stream")
async def observe_task(
    task_id: str,
    registry: TaskRegistry = Depends(get_task_registry),
    repository: TaskRepository = Depends(get_task_repository),
) -> StreamingResponse:
    """观察一个任务的事件流（AGENTS.md §18/§19）。

    - 任务在本进程内有事件通道（运行中或刚结束）→ 回放全部缓冲事件并跟随；
    - 通道已淘汰但 SQLite 有记录 → 用落库结果合成一条终态事件；
    - 都不存在 → 404。

    前端刷新页面后据此重建进度；重复订阅（多标签页）互不影响。
    """
    channel = registry.channel(task_id)
    record = None if channel is not None else await repository.get_task(task_id)
    if channel is None and record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    if channel is not None:

        async def source() -> AsyncIterator[str]:
            async for event in channel.follow():
                yield _sse(event)

    else:

        async def source() -> AsyncIterator[str]:
            assert record is not None
            yield _sse(_synthesized_terminal(record))

    return _stream_response(source())


def _synthesized_terminal(record: Any) -> dict[str, Any]:
    """任务已不在本进程（重启 / 通道淘汰）时，用落库记录合成终态事件。"""
    result = record.result or {}
    status_value = record.status
    base: dict[str, Any] = {
        "task_id": record.task_id,
        "status": status_value,
    }
    if status_value == "completed":
        base.update(
            {
                "event": "task_completed",
                "status": "completed",
                "message": "任务完成",
                "result": result,
            }
        )
        return base
    if status_value == "cancelled":
        base.update(
            {
                "event": "task_cancelled",
                "status": "cancelled",
                "message": "任务已被终止",
                "error_type": record.error_type or "task_cancelled",
            }
        )
        return base
    if status_value == "running":
        # 理论上只会出现在重启后状态残留：如实告知进度不可恢复
        base.update(
            {
                "event": "task_failed",
                "status": "error",
                "message": "任务进度已丢失（后端可能重启过），请使用「重新生成」",
                "error_type": "interrupted",
            }
        )
        return base
    base.update(
        {
            "event": "task_failed",
            "status": "error",
            "message": f"任务执行失败（{record.error_type or 'unknown'}）",
            "error_type": record.error_type or "unknown",
        }
    )
    return base
