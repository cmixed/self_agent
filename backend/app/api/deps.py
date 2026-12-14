"""FastAPI 依赖项。

- ``build_*`` 是普通构造函数，服务层与测试都可直接调用；
- ``get_*`` 是给 FastAPI 的依赖包装，测试可用 ``app.dependency_overrides`` 替换。

RAG Tool 通过 ``build_rag_tool`` 延迟创建：不需要检索的任务不会触发
Embedding 模型加载。
"""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException
from langgraph.checkpoint.base import BaseCheckpointSaver

from app.agents.skills import CatalogEntry
from app.auth.service import AuthService
from app.core import task_registry as core_task_registry
from app.core.checkpoint import CheckpointStore
from app.core.config import get_settings
from app.core.task_registry import TaskRegistry
from app.embedding.factory import get_embedding_provider
from app.llm.base import LLMProvider
from app.llm.factory import get_llm
from app.memory.api_keys import ApiKeyRepository
from app.memory.collections import CollectionRepository
from app.memory.groups import GroupRepository
from app.memory.knowledge import KnowledgeRepository
from app.memory.mcp_tokens import McpTokenRepository
from app.memory.repository import MemoryRepository, TaskRepository
from app.memory.sqlite import SqliteDatabase
from app.memory.team_assistant import ProposalRepository
from app.memory.users import ROLE_ADMIN, STATUS_ACTIVE, UserRecord, UserRepository
from app.rag.retriever import Retriever
from app.rag.store import ChromaStore
from app.rag.tools import RagTool
from app.services.access import AccessService
from app.services.api_key_service import ApiKeyService
from app.services.backup_service import BackupService
from app.services.category_service import CategoryService
from app.services.collection_service import CollectionService
from app.services.document_service import DocumentService
from app.services.email_service import EmailService
from app.services.group_service import GroupService
from app.services.knowledge_package_service import KnowledgePackageService
from app.services.knowledge_service import KnowledgeService
from app.services.mcp_token_service import McpTokenService
from app.services.memory_package_service import MemoryPackageService
from app.services.memory_service import MemoryService
from app.services.output_mode_service import OutputModeResolver
from app.services.preset_package_service import PresetPackageService
from app.services.preset_service import PresetService
from app.services.provider_service import ProviderService
from app.services.skill_generation_service import SkillGenerationService
from app.services.skill_service import SkillService
from app.services.task_service import TaskService
from app.services.team_assistant_service import TeamAssistantService
from app.services.verbatim_service import VerbatimService
from app.skills.package import SkillPackageService
from app.skills.store import SkillFileStore
from app.skills.system import SYSTEM_VERBATIM_SKILL_ID, system_verbatim_entry

_store: ChromaStore | None = None
_retriever: Retriever | None = None
_task_repository: TaskRepository | None = None
_memory_repository: MemoryRepository | None = None
_skill_store: SkillFileStore | None = None
_skill_package_service: SkillPackageService | None = None
_database: SqliteDatabase | None = None
_checkpoint_store: CheckpointStore | None = None
_email_service: EmailService | None = None
_auth_service: AuthService | None = None
_api_key_service: ApiKeyService | None = None
_preset_package_service: PresetPackageService | None = None
_memory_package_service: MemoryPackageService | None = None
_knowledge_package_service: KnowledgePackageService | None = None
_backup_service: BackupService | None = None


def build_chroma_store() -> ChromaStore:
    """进程级缓存的向量集合（避免每次请求重新打开 Chroma）。

    这里只用**配置**构造签名，不加载 Embedding 模型：
    向量维度推迟到首次入库时由 :meth:`ChromaStore.ensure_dimension` 记录/校验，
    因此「列出文档」「删除文档」等操作不会触发 100MB 模型的加载。
    """
    global _store
    if _store is None:
        settings = get_settings()
        _store = ChromaStore(
            persist_dir=settings.chroma_dir,
            collection_name=settings.chroma_collection,
            embedding_signature={
                "provider": settings.embedding_provider.strip().lower(),
                "model": settings.embedding_model,
            },
        )
    return _store


def build_retriever() -> Retriever:
    """进程级缓存的检索器：让 query 缓存跨任务复用，且只构造一次。

    缓存 key 含 Embedding 签名与 ChromaStore 写入版本，文档变化后旧结果自动失效。
    """
    global _retriever
    if _retriever is None:
        settings = get_settings()
        _retriever = Retriever(
            get_embedding_provider(),
            build_chroma_store(),
            top_k=settings.retrieval_top_k,
        )
        _retriever.configure_cache(
            ttl_seconds=settings.retrieval_cache_ttl_seconds,
            max_entries=settings.retrieval_cache_max_entries,
        )
    return _retriever


def build_rag_tool() -> RagTool:
    return RagTool(build_retriever())


def build_document_service() -> DocumentService:
    settings = get_settings()
    return DocumentService(
        provider_factory=get_embedding_provider,
        store=build_chroma_store(),
        documents_dir=settings.documents_dir,
        access=build_access_service(),
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        embed_batch_size=settings.embedding_batch_size,
    )


def build_knowledge_repository() -> KnowledgeRepository:
    return KnowledgeRepository(build_database())


def build_group_repository() -> GroupRepository:
    return GroupRepository(build_database())


def build_access_service() -> AccessService:
    """能力解析：一次请求内按成员身份把共享关系并成能力集合。"""
    return AccessService(build_knowledge_repository(), build_group_repository())


def build_knowledge_service() -> KnowledgeService:
    return KnowledgeService(
        build_knowledge_repository(),
        build_group_repository(),
        build_user_repository(),
        build_document_service,
    )


def build_group_service() -> GroupService:
    return GroupService(
        build_group_repository(), build_user_repository(), build_knowledge_repository()
    )


def build_collection_repository() -> CollectionRepository:
    return CollectionRepository(build_database())


def build_collection_service() -> CollectionService:
    """资料集只聚合库、不参与能力结算；批量授权复用 KnowledgeService 的审批流。"""
    return CollectionService(
        build_collection_repository(),
        build_knowledge_repository(),
        build_user_repository(),
        build_access_service(),
        build_knowledge_service(),
        build_document_service(),
    )


def build_team_assistant_service(provider: LLMProvider) -> TeamAssistantService:
    """团队操作提案：AI 只出计划，执行一律回到 group / knowledge / collection service。"""
    return TeamAssistantService(
        proposals=ProposalRepository(build_database()),
        groups=build_group_service(),
        group_repo=build_group_repository(),
        collections=build_collection_service(),
        collection_repo=build_collection_repository(),
        knowledge=build_knowledge_service(),
        knowledge_repo=build_knowledge_repository(),
        users=build_user_repository(),
        access=build_access_service(),
        llm=provider,
    )


# --- FastAPI 依赖包装 ---


def get_llm_provider() -> LLMProvider:
    return get_llm()


def get_chroma_store() -> ChromaStore:
    return build_chroma_store()


def get_retriever() -> Retriever:
    return build_retriever()


def get_document_service() -> DocumentService:
    return build_document_service()


def get_knowledge_service() -> KnowledgeService:
    return build_knowledge_service()


def get_group_service() -> GroupService:
    return build_group_service()


def get_collection_service() -> CollectionService:
    return build_collection_service()


def get_team_assistant_service(
    provider: LLMProvider = Depends(get_llm_provider),
) -> TeamAssistantService:
    return build_team_assistant_service(provider)


def build_database() -> SqliteDatabase:
    """进程级缓存的 SQLite 数据库句柄。"""
    global _database
    if _database is None:
        _database = SqliteDatabase(get_settings().sqlite_path)
    return _database


def build_checkpoint_store() -> CheckpointStore:
    """构造（不启动）Checkpoint 存储；生命周期由应用 lifespan 管理。"""
    global _checkpoint_store
    if _checkpoint_store is None:
        _checkpoint_store = CheckpointStore(get_settings().checkpoint_path)
    return _checkpoint_store


def get_checkpoint_store() -> CheckpointStore | None:
    return _checkpoint_store


def get_checkpointer() -> BaseCheckpointSaver | None:
    store = get_checkpoint_store()
    return store.saver if store is not None else None


def build_task_repository() -> TaskRepository:
    global _task_repository
    if _task_repository is None:
        _task_repository = TaskRepository(build_database())
    return _task_repository


def build_memory_repository() -> MemoryRepository:
    global _memory_repository
    if _memory_repository is None:
        _memory_repository = MemoryRepository(build_database())
    return _memory_repository


def build_skill_store() -> SkillFileStore:
    """进程级缓存的技能目录（文件是唯一内容源）。"""
    global _skill_store
    if _skill_store is None:
        _skill_store = SkillFileStore(get_settings().skills_dir)
    return _skill_store


def build_skill_service() -> SkillService:
    return SkillService(build_skill_store())


def build_skill_package_service() -> SkillPackageService:
    global _skill_package_service
    if _skill_package_service is None:
        _skill_package_service = SkillPackageService(build_skill_store())
    return _skill_package_service


def build_verbatim_service(provider: LLMProvider) -> VerbatimService:
    """原文输出服务：显式文档路径不加载 Embedding，自动选择才按需检索。"""
    return VerbatimService(
        llm=provider,
        document_service_provider=build_document_service,
        rag_tool_provider=build_rag_tool,
    )


def build_skill_generation_service() -> SkillGenerationService:
    """从文档生成技能草稿（不落库）；LLM 与文档服务按请求构造。"""
    settings = get_settings()
    return SkillGenerationService(
        llm=get_llm(),
        document_service=build_document_service(),
        skill_service=build_skill_service(),
        max_chars=settings.skill_generate_max_chars,
    )


def get_skill_generation_service() -> SkillGenerationService:
    return build_skill_generation_service()


def build_preset_service() -> PresetService:
    return PresetService(build_database())


def build_category_service() -> CategoryService:
    return CategoryService(build_database())


def build_provider_service() -> ProviderService:
    return ProviderService(build_database())


def build_user_repository() -> UserRepository:
    return UserRepository(build_database())


def build_auth_service() -> AuthService:
    """登录服务：令牌解析、成员管理、邮箱验证码重置。"""
    global _auth_service
    if _auth_service is None:
        _auth_service = AuthService(
            build_user_repository(), get_settings(), email_service=build_email_service()
        )
    return _auth_service


def build_api_key_repository() -> ApiKeyRepository:
    return ApiKeyRepository(build_database())


def build_api_key_service() -> ApiKeyService:
    """对外接口密钥：签发 / 吊销 / 校验。"""
    global _api_key_service
    if _api_key_service is None:
        _api_key_service = ApiKeyService(build_api_key_repository(), build_user_repository())
    return _api_key_service


def build_mcp_token_repository() -> McpTokenRepository:
    return McpTokenRepository(build_database())


def build_mcp_token_service() -> McpTokenService:
    """MCP 专用令牌：按 scope 限制外部 AI 客户端可调用的工具。"""
    return McpTokenService(build_mcp_token_repository(), build_user_repository())


def get_api_key_user(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> UserRecord:
    """对外接口鉴权：密钥所属成员即当前身份（可见范围照旧生效）。"""
    user = build_api_key_service().authenticate(x_api_key or "")
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="无效或已吊销的 API Key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return user


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    scheme, _, token = authorization.partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def get_current_user(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> UserRecord:
    """当前成员：只认 Bearer 令牌。

    ``allow_header_user`` 为 True 时才接受 X-User-Id 头——该开关默认关闭，
    仅测试与单机排障使用（否则改个头就能冒充任何人）。
    """
    settings = get_settings()
    token = _bearer_token(authorization)
    if token:
        user = build_auth_service().resolve_token(token)
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="登录已过期，请重新登录",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user

    if not settings.allow_header_user:
        raise HTTPException(
            status_code=401,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 例外路径：仅在 allow_header_user=True 时可达（测试 / 单机排障）
    candidate = (x_user_id or "").strip() or settings.default_user_id.strip()
    repository = build_user_repository()
    if candidate:
        existing = repository.get_by_id(candidate)
        if existing is not None:
            return existing
        return UserRecord(
            user_id=candidate,
            username=None,
            display_name=candidate,
            email=None,
            role=ROLE_ADMIN if candidate == settings.default_user_id else "member",
            status=STATUS_ACTIVE,
            created_at="",
            last_login_at=None,
        )

    # 没配锚点（DEFAULT_USER_ID 留空）时按「首个可用管理员」处理：
    # 单机排障本来就只有一个身份，没必要再造一个字面量 uid。
    admin = next((user for user in repository.list_all() if user.is_admin and user.is_active), None)
    if admin is None:
        raise HTTPException(
            status_code=401,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return admin


def require_admin(user: UserRecord = Depends(get_current_user)) -> UserRecord:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def get_user_id(current: UserRecord = Depends(get_current_user)) -> str:
    """成员 id：供各业务路由做数据隔离（团队版由登录态决定）。"""
    return current.user_id


async def get_task_service(provider: LLMProvider = Depends(get_llm_provider)) -> TaskService:
    settings = get_settings()
    # 技能目录在任务开始时快照（运行中修改技能不影响本次任务）
    skill_service = build_skill_service()
    skills = await skill_service.enabled_skills()
    resources = await skill_service.resources_for_skills([skill.skill_id for skill in skills])
    catalog: list[CatalogEntry] = [
        {
            "skill_id": skill.skill_id,
            "name": skill.name,
            "description": skill.description,
            "content": skill.content,
            # L3：附件正文随快照加载，但只有模型请求时才进入提示词
            "resources": [
                {"name": item.name, "content": item.content}
                for item in resources.get(skill.skill_id, [])
            ],
        }
        for skill in skills
    ]
    # 系统原文能力不是用户可编辑技能：始终加入目录（不受 use_skills 开关影响）。
    if not any(item["skill_id"] == SYSTEM_VERBATIM_SKILL_ID for item in catalog):
        catalog.append(system_verbatim_entry())
    return TaskService(
        provider,
        rag_tool_provider=build_rag_tool,
        skill_catalog=catalog,
        verbatim_provider=build_verbatim_service,
        repository=build_task_repository(),
        checkpointer=get_checkpointer(),
        max_retries=settings.max_retries,
        target_sections=settings.effective_target_sections,
        max_sections=settings.effective_max_sections,
        target_total_chars=settings.effective_total_chars,
        default_depth=settings.default_depth,
    )


def get_output_mode_resolver(
    provider: LLMProvider = Depends(get_llm_provider),
) -> OutputModeResolver:
    """「自动」输出方式的判定器：与任务共用同一个模型 Provider。"""
    return OutputModeResolver(provider)


def get_task_repository() -> TaskRepository:
    return build_task_repository()


def get_task_registry() -> TaskRegistry:
    """FastAPI 依赖：进程内运行任务注册表（测试可用 dependency_overrides 替换）。"""
    return core_task_registry.get_task_registry()


def get_memory_repository() -> MemoryRepository:
    return build_memory_repository()


def get_skill_service() -> SkillService:
    return build_skill_service()


def get_skill_package_service() -> SkillPackageService:
    return build_skill_package_service()


def get_preset_service() -> PresetService:
    return build_preset_service()


def get_category_service() -> CategoryService:
    return build_category_service()


def get_provider_service() -> ProviderService:
    return build_provider_service()


def build_email_service() -> EmailService:
    """进程级缓存：发送冷却需要跨请求保留状态。"""
    global _email_service
    if _email_service is None:
        _email_service = EmailService(get_settings())
    return _email_service


def get_email_service() -> EmailService:
    return build_email_service()


def build_preset_package_service() -> PresetPackageService:
    """进程级缓存：导入预览 token 需要跨请求保留。"""
    global _preset_package_service
    if _preset_package_service is None:
        _preset_package_service = PresetPackageService(
            build_preset_service(),
            build_category_service(),
            build_document_service(),
        )
    return _preset_package_service


def get_preset_package_service() -> PresetPackageService:
    return build_preset_package_service()


def build_memory_package_service() -> MemoryPackageService:
    global _memory_package_service
    if _memory_package_service is None:
        _memory_package_service = MemoryPackageService(MemoryService(build_memory_repository()))
    return _memory_package_service


def get_memory_package_service() -> MemoryPackageService:
    return build_memory_package_service()


def build_knowledge_package_service() -> KnowledgePackageService:
    global _knowledge_package_service
    if _knowledge_package_service is None:
        _knowledge_package_service = KnowledgePackageService(
            build_document_service(), build_category_service()
        )
    return _knowledge_package_service


def get_knowledge_package_service() -> KnowledgePackageService:
    return build_knowledge_package_service()


def build_backup_service() -> BackupService:
    """进程级缓存：全局导入预览 token 需要跨请求保留。"""
    global _backup_service
    if _backup_service is None:
        _backup_service = BackupService(
            build_preset_package_service(),
            build_memory_package_service(),
            build_knowledge_package_service(),
            build_skill_package_service(),
            build_skill_service(),
        )
    return _backup_service


def get_backup_service() -> BackupService:
    return build_backup_service()


def get_memory_service(
    provider: LLMProvider = Depends(get_llm_provider),
) -> MemoryService:
    return MemoryService(build_memory_repository(), provider)


def reset_caches() -> None:
    """仅用于测试：清空进程级缓存的向量集合与持久化句柄。"""
    global _store, _task_repository, _memory_repository
    global _skill_store, _skill_package_service, _database, _email_service
    global _preset_package_service, _memory_package_service, _knowledge_package_service
    global _backup_service, _auth_service, _api_key_service
    _store = None
    _retriever = None
    _task_repository = None
    _memory_repository = None
    _skill_store = None
    _skill_package_service = None
    _database = None
    _email_service = None
    _preset_package_service = None
    _memory_package_service = None
    _knowledge_package_service = None
    _backup_service = None
    _auth_service = None
    _api_key_service = None
