"""FastAPI 应用入口。

启动：``uv run uvicorn app.main:app --reload``（在 backend/ 目录下执行）。
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware

from app import __version__
from app.api import (
    api_keys,
    auth,
    backup,
    categories,
    chat,
    collections,
    documents,
    email,
    groups,
    health,
    knowledge,
    mcp_tokens,
    members,
    memory,
    presets,
    profile,
    providers,
    providers_crud,
    public,
    skills,
    tasks,
    team,
    team_assistant,
)
from app.api import settings as settings_api
from app.api.deps import (
    build_auth_service,
    build_checkpoint_store,
    build_chroma_store,
    build_database,
    build_knowledge_service,
    build_preset_service,
    build_provider_service,
    build_skill_service,
    build_skill_store,
    build_task_repository,
    get_checkpoint_store,
)
from app.api.errors import register_exception_handlers
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.task_registry import get_task_registry
from app.embedding.factory import get_embedding_provider
from app.llm.factory import close_llm, current_llm_provider
from app.skills.migration import migrate_skills_from_sqlite

logger = get_logger(__name__)


async def _warm_embedding() -> None:
    """后台加载 Embedding 模型，避免首次检索阻塞事件循环。"""
    try:
        await asyncio.to_thread(get_embedding_provider)
        logger.info(
            "Embedding 模型预热完成",
            extra={"event": "embedding_warmup", "status": "ok"},
        )
    except Exception as exc:  # pragma: no cover - 预热失败不阻塞启动
        logger.warning(
            f"Embedding 模型预热失败：{exc}",
            extra={"event": "embedding_warmup_failed", "status": "warning"},
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    configure_logging()
    settings = get_settings()
    warmup_task: asyncio.Task[None] | None = None
    await asyncio.to_thread(build_database().initialize)
    # 团队版：确保存在管理员账号（旧默认用户会被就地升级，历史数据不丢）
    try:
        admin = await asyncio.to_thread(build_auth_service().bootstrap)
        logger.info(
            f"成员体系就绪，管理员账号：{admin.username or admin.user_id}",
            extra={"event": "auth_bootstrap", "status": "ok"},
        )
    except Exception as exc:  # pragma: no cover - 初始化失败不应阻塞启动
        logger.warning(f"管理员初始化失败：{exc}", extra={"event": "auth_bootstrap_failed"})
    # uid 规整：把旧库里的 ``u-xxxx`` / ``local-user`` 改成「字母 + 数字」，并同步
    # 所有引用列。**必须排在 bootstrap 之后**——bootstrap 靠 default_user_id 找回
    # 旧默认用户并就地升级，先改名会让它找不到那行、另建管理员、把数据留在孤儿账号下。
    try:
        renamed = await asyncio.to_thread(build_database().normalize_user_ids)
        if renamed:
            logger.info(
                f"已规整 {len(renamed)} 个成员 id",
                extra={"event": "user_ids_normalized", "status": "ok"},
            )
    except Exception as exc:  # pragma: no cover - 规整失败不应阻塞启动
        logger.warning(f"成员 id 规整失败：{exc}", extra={"event": "user_ids_normalize_failed"})
    # 团队知识库就位 + 历史文档归位（旧文档没有 kb_id：team → 团队库，
    # private → 上传者的个人库），幂等；失败不阻塞启动，首次访问再报错
    try:
        await asyncio.to_thread(build_chroma_store)
        await build_knowledge_service().bootstrap()
    except Exception as exc:  # pragma: no cover - 迁移失败不应阻塞启动
        logger.warning(f"知识库初始化失败：{exc}", extra={"event": "kb_bootstrap_failed"})
    # 装载 UI 管理的自定义 Provider 到内存注册表（工厂同步读取，见 llm/registry.py）
    try:
        await build_provider_service().refresh_registry()
    except Exception as exc:  # pragma: no cover - 配置异常不应阻塞启动
        logger.warning(f"自定义 Provider 装载失败：{exc}", extra={"event": "providers_load_failed"})
    reconciled = await build_task_repository().reconcile_running_tasks()
    if reconciled:
        logger.warning(
            f"已将 {reconciled} 条重启前遗留的「运行中」任务标记为已取消",
            extra={"event": "tasks_reconciled", "status": "ok"},
        )
    # 预热向量库连接：Chroma 首次打开约 0.3-0.5s，放到启动阶段，
    # 避免工作台/知识库的首个请求卡顿（失败不阻塞启动，首次请求再报错）
    with contextlib.suppress(Exception):
        await asyncio.to_thread(build_chroma_store)

    # Embedding 模型在后台线程加载：不阻塞启动，首次检索 / 上传直接命中缓存。
    if settings.embedding_warmup:
        warmup_task = asyncio.create_task(_warm_embedding())

    # 内置技能 seed（幂等：已存在的不覆盖，用户修改保留）。
    # 默认关闭：清空测试数据后重启不应「复活」内置技能；需要时显式开启。
    # 先执行旧 SQLite 技能表到文件目录的一次性迁移（幂等，失败保留旧表）。
    skill_store = build_skill_store()
    await skill_store.ensure_root()
    try:
        migrated_skills = await migrate_skills_from_sqlite(settings.sqlite_path, skill_store)
        if migrated_skills:
            logger.info(
                f"已迁移 {migrated_skills} 个技能到文件目录",
                extra={"event": "skills_migrated", "status": "ok"},
            )
    except Exception as exc:
        logger.warning(
            f"技能迁移失败（旧表保留，下次启动重试）：{exc}",
            extra={"event": "skills_migration_failed"},
        )
    if settings.seed_builtin_skills:
        await build_skill_service().ensure_seeded()
    await build_preset_service().ensure_seeded()
    if settings.checkpoint_enabled:
        await build_checkpoint_store().start()
    logger.info(
        "应用启动 "
        f"env={settings.app_env} provider={current_llm_provider()} "
        f"llm_configured={settings.provider_configured(current_llm_provider())} "
        f"checkpoint={settings.checkpoint_enabled}",
        extra={"event": "startup", "status": "ok"},
    )
    try:
        yield
    finally:
        # 取消仍在后台执行的任务（事件与浏览器连接解耦后，任务不再随请求结束）
        await get_task_registry().shutdown()
        if warmup_task is not None:
            warmup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await warmup_task
        store = get_checkpoint_store()
        if store is not None:
            await store.close()
        await close_llm()
        logger.info("应用关闭", extra={"event": "shutdown", "status": "ok"})


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="基于 RAG 的团队知识库助手智能体",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        GZipMiddleware,
        minimum_size=1024,
        # 默认已排除 SSE / 图片 / 音视频 / zip；PDF 与二进制附件本身已压缩，
        # 再 gzip 只浪费 CPU
        exclude_content_types=(
            *DEFAULT_EXCLUDED_CONTENT_TYPES,
            "application/pdf",
            "application/octet-stream",
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(members.router)
    app.include_router(profile.router)
    app.include_router(api_keys.router)
    app.include_router(mcp_tokens.router)
    app.include_router(public.router)
    app.include_router(settings_api.router)
    app.include_router(skills.router)
    app.include_router(presets.router)
    app.include_router(categories.router)
    app.include_router(providers.router)
    app.include_router(providers_crud.router)
    app.include_router(chat.router)
    app.include_router(tasks.router)
    app.include_router(email.router)
    app.include_router(backup.router)
    app.include_router(documents.router)
    app.include_router(knowledge.router)
    app.include_router(knowledge.share_router)
    app.include_router(collections.router)
    app.include_router(collections.matrix_router)
    app.include_router(groups.router)
    app.include_router(team.router)
    app.include_router(team_assistant.router)
    app.include_router(memory.router)
    register_exception_handlers(app)
    return app


app = create_app()
