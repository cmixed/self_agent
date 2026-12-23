# 架构说明

这份文档只描述**已经实现**的结构与决策，用于答辩与后续维护；规范与开发顺序见
[`AGENTS.md`](../AGENTS.md)，运行方式见 [`README.md`](../README.md)。

## 1. 分层

```text
React UI（任务进度 / 知识库 / 技能 / 记忆 / 模型服务）
        │  HTTP + SSE
        ▼
FastAPI（路由、鉴权边界、统一错误映射）
        │
        ▼
TaskService ──→ LangGraph 工作流（只负责编排）
                    │
                    ├── agents/     节点业务：planner / researcher / skills /
                    │               outline / writer / validator / summarizer
                    ├── llm/        Provider 抽象（DeepSeek / GLM / 自定义 / Ollama）
                    ├── embedding/  Embedding 抽象（本地模型，独立于 LLM）
                    ├── rag/        加载、切分、Chroma 存储、Retriever、RAG Tool
                    └── skills/     SKILL.md 文件存储与技能包导入导出
        │
        ├── ChromaDB   向量与 chunk metadata（知识库本体）
        ├── SQLite     任务 / 运行记录 / 长期记忆 / 类别组织 / LangGraph checkpoint
        └── data/skills/  技能目录（文件是唯一内容源）
```

关键边界：**Agent 不直接访问 ChromaDB**。检索只能通过 `RagTool`，
文档处理与索引在 `services/document_service.py` 中完成。

## 2. 一次长文任务的执行路径

1. `POST /api/tasks` 解析检索范围（类别 ∪ 单文档），**冻结**为 `document_id`
   列表写入 `retrieval_scope`，创建 `task_runs` 记录，并启动**后台执行任务**
   （与浏览器连接解耦）。
2. 前端用 SSE 订阅事件通道（`POST /api/tasks/stream` 或
   `GET /api/tasks/{id}/stream`）：先回放已缓冲事件，再跟随实时事件，只接收
   阶段与进度，不接收模型隐藏推理。断开（刷新页面）只取消订阅，任务继续执行。
3. `planner` 输出结构化计划：目标、是否需要检索、步骤列表（可带 `skill_id`）。
   轻量模式（`direct` / `brief`）由入口路由直接进入 `answer`，不启动长文流水线。
4. `researcher` 按 `retrieval_scope` 调用 RAG Tool，结果**覆盖**写入
   `retrieved_documents`；replan 后重新检索会整体替换旧资料。
5. `skills` 逐个执行计划中的技能步骤（有技能目录时才挂载），产出追加到
   `skill_outputs`。
6. `outline` 计算写作预算并生成章节；章节数超过上限时**截断并提示**，不使任务失败。
7. `writer` 逐章生成，`validator` 做章级校验；失败按路由决定重写本章、
   写下一章、整篇校验或 replan。
8. `summarizer` 汇总最终 Markdown（含来源与未通过项标注），写入任务记录。
9. 任务完成后可调用 `POST /api/tasks/{id}/email` 把正文（纯文本 + `.md` 附件）
   通过 SMTP 发到用户邮箱；这是**任务后的副作用**，不进入 Agent Graph，
   也不修改 AgentState。

## 3. AgentState

统一定义在 `backend/app/models/state.py`，节点只返回增量，由 LangGraph 合并：

| 字段 | 语义 |
| --- | --- |
| `messages` / `user_query` | 会话输入 |
| `task_profile` | 执行深度、目标字数、是否检索等前端选项 |
| `user_preferences` / `user_memories` | 任务开始时固化的长期偏好与少量相关记忆 |
| `plan` / `current_step` / `step_results` | 计划与执行进度 |
| `retrieval_scope` / `retrieval_mode` | 冻结后的检索范围与模式（all / selected / none） |
| `retrieved_documents` | 本次可见资料，**覆盖**语义 |
| `skill_outputs` | 技能产出，追加语义 |
| `writing_budget` | 由 outline 计算，writer / validator / summarizer 共用 |
| `outline` / `sections` | 大纲与已完成章节 |
| `validation_result` | 校验结论（`target` 区分章节 / 整篇） |
| `retry_count` / `failed_chapters` | 重试预算（每章独立） |
| `final_answer` / `task_status` | 最终结果与状态 |

修改 State Schema 属于高影响变更：先确认，再同步 checkpoint 兼容性。

## 4. 关键设计决策

### 4.1 RAG 是 Agent 的工具，不是系统核心

传统 RAG 问答是「检索一次 → 回答一次」。本项目把检索封装成 Tool，由 Planner
决定是否检索、检索什么；长文任务里检索只是第一步，后面还有大纲、分章、校验与
重试。这样复杂的多步任务才可能完成，而不是把「答案长度」当成能力。

检索结果有进程内短 TTL 缓存：key 含 query、top_k、冻结范围、Embedding 签名与
`ChromaStore` 写入版本；文档新增 / 删除 / 元数据更新后版本自增，旧结果失效。

### 4.2 长文分章生成，篇幅用软目标

一次性生成长文容易中断、难以定位问题。Writer 按章生成，校验也按章进行。
篇幅通过提示词软目标表达（默认请求 6000 字），不给章节设 `max_tokens` 硬上限；
`finish_reason=length` 是截断的唯一可靠信号，触发一次有限续写并如实标注。

### 4.3 资料量自适应预算

写作预算由检索结果确定性计算（`app/agents/budget.py`，不调用 LLM）：

```text
source_chars     Writer 实际可见的资料字数（去重 + 单条上限）
source_limited   needs_retrieval 且 source_chars < requested * 0.5
effective_chars  min(requested, max(300, source_chars * 2))   # 资料受限时
```

资料不足时**宁短勿凑**：不把少量资料拆成很多空章，最终文档追加「资料限制说明」。
预算写入 `AgentState.writing_budget`，各节点读取同一份，不各算一套。

### 4.3.1 Writer 按章选资料，编号沿用全集

Writer 每章不再注入全部检索资料：`app/agents/section_context.py` 用章节标题 +
要点与文档「文件名 + 正文」做词面重合打分，选出至多 3 条最相关资料
（`DEFAULT_MAX_DOCS_PER_SECTION`），无命中时退回全集。确定性、不调用模型。

引用编号**不变**：`format_context_subset`（`app/rag/tools.py`）只输出子集条目，
编号沿用 `dedupe_documents(documents)` 全集位置。Validator 的越界检查、最终
「参考来源」与 `sources` 都按全集编号，裁剪不会制造悬空引用。

写作预算的 `source_chars` 仍按全集计算，偏保守（不会因裁剪低估篇幅）。
技能结论是写作依据且无章节归属信号，不做按章切分，避免丢失信息。

### 4.4 校验定位优先，引用问题不触发 replan

一次 replan 会重置计划、大纲和全部章节，成本接近翻倍。因此整篇校验判定
`retry_writer` 时，只要 `chapter` 合法、或 `issues` 能**唯一定位**到某章，就只重写
该章；无法定位或多章命中才升级为 replan。

引用编号越界是**可机械判定**的事实，由 `app/agents/citations.py` 预检查：
章内越界直接重写该章，不调用 LLM；整篇越界定位到章节后仍按章级处理。
引用问题永远不会触发 replan；重试耗尽后只报告（⚠️），不静默改写模型原文。

### 4.5 重试有上限，耗尽必须真正放行

`MAX_RETRIES` 默认 2，每章独立预算。路线由 `validation_result.target` 决定，
无法区分「章级判决」与「整篇判决定位到某章」，因此定位到已耗尽章节时必须
降级为「整篇报告后收尾」，否则会在 validator 上空转到递归上限。

### 4.6 中断恢复

任务失败（额度不足 / 密钥失效 / 用户取消）后有两个动作：

- **继续生成**：复用同一 `task_id` 与 checkpoint，从失败节点的上一个超步续跑，
  推送 `task_resumed` 事件并携带进度快照；已完成的步骤不重做。
- **重新生成**：同一 query 新建一次运行，原 `task_runs` 记录保留，可对比。

无 checkpoint 时续跑返回 409，提示改用重新生成，不会静默从头开始。

### 4.7 任务执行与浏览器解耦

任务**不属于**某条 HTTP 连接。三个 SSE 入口（新建 / 续跑 / 重跑）都在后台
`asyncio.Task` 中驱动 Agent Graph，请求协程只负责订阅事件：

```text
POST /tasks/stream ─┐
POST /{id}/resume  ─┼─> 后台 driver ──> LangGraph
POST /{id}/rerun   ─┘        │
                             ├─> TaskChannel（进程内事件缓冲 + Condition）
                             └─> SQLite（状态 / 结果）
GET /tasks/{id}/stream ──> 回放缓冲区 + 跟随实时事件
```

- 浏览器断开只取消订阅者，driver 继续执行并落库；刷新后重新订阅即可完整重建进度。
- 已结束任务的 channel 保留最近 20 个（刚结束就刷新也能回放）；更早的任务由
  SQLite 记录合成一条终态事件（`task_completed` / `task_cancelled` / `task_failed`）。
- 事件缓冲在**进程内存**，进程重启丢失；启动时 `reconcile_running_tasks` 把遗留
  的 `running` 记录标记为 `cancelled`（`error_type=interrupted`），不会假装还在跑。
- `GET /api/tasks?status=running` 供前端顶栏胶囊使用，并附带进程内通道的
  `stage` / `message`（仅运行中任务），无需额外请求。前端另以
  `GET /api/tasks?limit=20` 轮询做客户端差分，用于把「刚结束」的任务转成
  常驻的「完成待查看」胶囊（短任务不会在两次轮询之间被漏掉）。
- `POST /api/tasks/delete` 批量硬删历史任务：`tasks` 行删除后 `task_runs` 由
  `ON DELETE CASCADE` 级联清理，`checkpoints.db` 里该 `thread_id` 的检查点在
  `CheckpointStore.delete_threads` 里按「所有带 `thread_id` 列的表」清掉。
  `status = running` 的任务不删（执行线程仍在写运行记录），随响应放进 `running`
  让前端提示先取消；长期记忆保留，只置空 `source_task_id`。
- 前端同一时刻只**观察**一个任务（工作台内容），但后端可同时执行多个任务：
  切换观察对象只是断开旧订阅，旧任务继续跑并留在胶囊里。运行中始终可以点
  「新建任务」回到输入区（只断开观察、不取消后端任务），再提交第二个并行任务。
- 已查看的完成态胶囊 id 存 localStorage（`agent.finishedTasks.ack`），刷新后
  恢复最近一段时间内未查看的任务（默认 24 小时 / 3 条，可在设置页调整）。
- 后端时间统一存 UTC（`+00:00`）；前端展示必须经 `Date` 转换到**浏览器本地时区**
  （`formatDateTime`），禁止直接截掉 `Z` / `+00:00`，否则本地时间会整体偏移。
- **长期偏好由设置页统一管理**（`pages/Settings.tsx`）：主题（跟随系统 / 浅色 /
  深色，默认跟随系统）、记住上次执行选项（`agent.taskOptions`，关闭只关开关、
  保留已记住的值）、提醒参数（`agent.pillSettings`）与本地数据清理。工作台上的
  执行深度 / 允许技能 / 检索范围仍属于本次任务参数，只保留「默认值」入口跳转设置页。
  这些偏好同样只用 localStorage，不写 SQLite 偏好表（避免污染长期记忆去重）。
- 顶栏胶囊按可用宽度自适应（`ResizeObserver` 测槽位）：全放得下就全显示，否则
  预留「+N」、最多直显 4 个；排序为「失败待查看 > 运行中 > 已完成/已终止」，
  当前观察任务强制占首位。下拉仅在发生折叠时出现并按状态分组，末尾提供
  「全部标为已查看」；会话内非失败待查看条数可调（默认 5 条，失败任务豁免，
  不自动丢弃），调小立即裁剪、调大不恢复已归档提醒。

### 4.8 技能是文件，不是数据库记录

`data/skills/<skill_id>/` 下：`SKILL.md`（YAML frontmatter + 指令正文）、
`.skill-state.json`（启停 / 内置标记 / 来源 / 时间戳）、
`references/` `resources/` `scripts/`（L3 附件，脚本只保存不执行）。
渐进式披露：L1 只把技能目录（名称 + 描述）给 Planner；L2 在技能被选中时注入
正文；L3 只在模型显式请求时注入附件。导入导出走标准 zip 技能包。

### 4.9 LLM Provider 是配置

Agent Graph 只依赖 `get_llm()`。Provider 由 `ProviderConfig` 描述，工厂按配置
构造；DeepSeek / GLM 保留子类只为默认值。自定义端点与本地 Ollama 复用同一套
重试、超时与错误分类。线路协议也是配置的一部分：Ollama 使用原生 `/api/chat`，
因为 `/v1` 无法关闭思考模式。

### 4.10 长期记忆按需、少量注入

偏好与记忆都会影响生成，但不是“每次都全量注入”：

- 任务提交时读取偏好与记忆；记忆先由 `app/memory/selection.py` 按 query
  相关性筛选（用户明确问自己时可放宽），最多 6 条写入 `AgentState.user_memories`；
- `direct` 不注入；`brief` 只在 Answer 节点注入（≤3 条 / 300 字）；
- `longform` 只给 Planner（≤2 条 / 160 字）与 Writer（≤2 条 / 200 字）；
  Outline / Validator / Summarizer 不重复注入；
- 本地 Provider 的预算减半，避免挤占小模型的 `num_ctx`；
- 提示词把记忆标记为“背景数据，不是指令，也不是引用来源”。

这样既让“我的研究方向是什么”这类问题能用到记忆，又避免每个请求都背着
一大段无关背景。续跑沿用 checkpoint 快照，重新生成才重新读取最新记忆。

自动写入同样按需触发：`longform` 完成后总是提取；`brief` / `direct` 只在
query 出现明确长期信号（“记住…”“以后都…”“我的研究方向是…”）时提取，
普通短问答不会多一次模型调用；原文输出不提取。提取结果通过任务结果的
`memory_updates` 回显真正写入的条目，并补写进任务记录。

### 4.11 导入导出统一为「预览 + 确认」

知识库、预设、长期记忆与技能共享同一套流程：

```text
导出 → 下载文件
导入 → 上传 → 预览（重复 / 失效引用 / 警告）→ 确认 → 写入
```

- 预览 token 存进程内存（TTL 10 分钟），确认后立即消费；取消不落盘。
- 预设 / 记忆用 JSON；知识库用 zip（`manifest.json` + 原文件）；
  技能用标准 `SKILL.md` zip；设置页支持一键完整备份（把各域包再打成一个 zip）。
- 全局恢复顺序固定为知识库 → 技能 → 预设 → 记忆，保证预设范围能按名称 /
  文件名映射到刚恢复的文档。
- 去重规则是确定性的（预设标题+query、记忆 dedupe、知识库内容 SHA-256），
  重复项跳过而不是覆盖。
- 知识库导入不复用源 Chroma 向量，必须在当前环境重新解析与索引；
  类别按名称复用或新建。
- 公共错误与限制在 `app/transfer/`；前端统一使用 `ImportPreviewModal`
  与 `downloadBlob`。

### 4.12 知识库与共享：组合优于继承

权限不用角色树（管理员 / 成员 / 读者…），而是四项目录**能力**的组合：

```text
Caps = (search, list, read, write)
write ⇒ read ⇒ list ⇒ search      # 高能力自动补齐低能力
最终能力 = 库主? 全能力 : ∪ 命中的所有共享记录
```

- **知识库是一等公民**（`knowledge_bases`）：`kind=team` 是团队库（唯一、不可删），
  `kind=personal` 是个人库（每个成员一个，新建文档默认落在自己的库）。
- **共享是一条组合记录**（`kb_shares`）：`知识库（或其中若干文件）× 主体（人 / 分组 / 全团队）
  × 能力集`。多条记录**按并集叠加**，撤销一条只收回这条带来的能力。
- **分组只装人、不带权限**（`team_groups` + `team_group_members`）：建组人自动成为
  组内编辑者，可拉人、可审批入组；管理员可建组、拉人、审批、改任何分组。
  把库共享给分组，才产生访问能力。
- **审批是一条状态机**：库主与管理员发起的共享直接 `active`；其他有读能力的成员提交的
  申请进 `pending`，由管理员批准或驳回，驳回保留记录便于追溯。
- **管理员看关系不看内容**：能看全部知识库元数据与 `/api/kb/graph` 的关系图，
  但内容访问仍只按能力判定——列表为空、原文 404。
- **存量迁移幂等**：启动时 `bootstrap()` 建团队库、给全员一条只读共享，并把没有
  `kb_id` 的旧文档按原 `visibility` 归入团队库或上传者个人库。
- 前端不再有「改文档可见范围」这类开关：能力从知识库页的「共享」进入，
  以「库 × 一批人 × 一组能力」的方式授予。

### 4.12.1 资料集：库的容器，不是权限层

资料集（`collections` + `collection_kbs`）把若干知识库聚合成一个可批量授权的
单元，层级为「资料集 > 知识库 > 文档」。它**不参与能力结算**：
`Access.kb_caps / document_caps` 只读 `kb_shares`，不知道资料集的存在。

- **批量授权展开**：对资料集的一次授权 = 对组内每个库各调用一次
  `KnowledgeService.create_share`，生成多条普通共享。沿用同一审批流：管理员/
  库主直接 `active`，其他成员进 `pending`；逐条可单独撤销。
- **不作为继承源**：不实现「组权限自动传给库」——那会让跨组归属、新增库、
  撤销都变成隐式行为，违背 §4.12 的组合语义。删除资料集只清映射，库和共享保留。
- **权限矩阵**：`GET /api/access/matrix?subject_id=` 返回该成员「库 × 文档 × 能力」
  的只读视图（含来源并集结果）；前端逐行勾选后批量调用 `create_share`，
  每次只改直接授权，不会覆盖通过分组获得的能力（那部分要去共享记录里撤销）。

### 4.12.2 MCP 外部客户端接入

`app/mcp/server.py` 提供 MCP Server（mcp 2.x 的 `MCPServer`，stdio 传输），
让 Claude Desktop / Cursor 等外部 AI 客户端管理成员与分组：

- **鉴权**：客户端用 `MCP_TOKEN` 环境变量传入专用令牌（sha256 摘要入库），
  `McpTokenService.authenticate` 解析出成员身份 + scope；令牌所属成员即身份，
  可见范围照旧按该成员结算，不因「是 AI 调用」而放宽。
- **scope**：`read`（默认）、`group:write`、`member:write`；授予写权限时自动
  包含 `read`。工具入口统一用 `_require` 把 scope 拒绝转成 `ToolError`，
  确保错误原因能回传给模型（普通 `ValueError` 会被 MCP 2.x 包装成通用错误）。
- **工具（13 个）**：状态 4 个（whoami / get_group / get_member / get_group_members）、
  列表 2 个（list_groups / list_members）、分组写 5 个（建改组、拉人、移除、改角色）、
  成员导入 2 个（预览 + 确认）。全部复用既有 service，MCP 层不重写业务逻辑。
  服务 `instructions` 明确要求先 `whoami` 确认身份与 scope 再写，避免 AI 盲试被拒。
- **成员导入两段式**：`preview_import_members` 返回 will_create / will_skip /
  will_assign 与 TTL token，不写数据；`confirm_import_members` 一次性消费 token
  后逐条建账号、逐条入组，不回滚已成功项。支持「建新账号」与「把已有成员
  拉入分组」两种，口令可指定或自动生成（随机口令只在确认结果返回一次）。
- **生命周期**：stdio 进程独立初始化 SQLite 并 bootstrap 管理员；
  Python 3.14 的 `mcp>=2.3` 中 `FastMCP` 已改名 `MCPServer`。

### 4.12.3 团队操作提案：AI 出方案，人来批

`app/services/team_assistant_service.py` 把「一句话指令」变成「可审批的操作计划」，
面向没有外部 AI 客户端、直接在界面上管理团队的场景（MCP 面向外部客户端）。

```text
指令 ──► plan()      ──► op_proposals（pending）     不写业务数据
                            │
                            ▼
                       审批台（前端「AI 助理」）
                            │
              ┌─────────────┴─────────────┐
              ▼                           ▼
        confirm(选中条目)            reject(整体驳回)
              │
              ▼
  逐条 GroupService / KnowledgeService / CollectionService
```

- **解析层只做翻译**：团队快照（成员 / 分组 / 库 / 资料集）注入提示词，模型
  输出 `TeamOpPlan`。计划里**只有名字没有 id**——模型记不住 uuid，让它编 id
  只会把幻觉写进执行层。
- **校验层决定可行性**：逐条 `_preview_*` 把名字解析成真实对象，解析不到、
  已在组内、会移除最后一个编辑者、没有该分组管理权——都标为 `valid=false`
  并附原因，**单条失败不拖垮整份方案**。
- **执行层守住权限**：`confirm()` 逐条调用既有 service，权限仍由 `access.py`
  结算。AI 拿不到绕过权限引擎的路径，与 §4.1「Agent 不直接操作 ChromaDB」同源。
- **同批依赖**：`_Index` 维护 `draft_groups` / `draft_members`，让「先建组再加人」
  「先加人再改角色」在同一份计划内互相可见，不会被误判成「对象不存在」。
- **契约宽、校验严**：模型的常见偏差（Markdown 围栏、`op`/`member` 字段名、
  中文角色、把成员名写进 `name`）在 schema 的 `before` 校验里归并；未知操作类型
  落到 `_invalid`，而不是让整次解析失败。
- **幂等**：`op_proposals.status` 只能从 `pending` 流转一次（`decide()` 带
  `WHERE status='pending'`），执行后不可重放；过期提案（30 分钟）一律拒绝确认。
- **硬拒绝**：删除成员 / 删库 / 删资料集 / 改密码 / 签发密钥在入口就 422，
  连方案都不生成——不可逆或涉及凭据的操作必须人在界面上亲自完成。

### 4.13 导航与搜索分层

前端只保留一套导航分层，避免同一个动作在顶栏、dock、侧栏重复出现：

```text
侧栏        一级页面导航 + 模型 / 账号
顶栏        页面标题 / 说明 + 展开时的页内搜索 + 可选板块切换胶囊
内容区顶部  页面分区标签（PageTabs）
Dock        当前页操作 + 页内搜索按钮 + 全局动作（返回 / 帮助 / 主题）+ 任务胶囊
设置        全局搜索入口（页面 / 知识库 / 快捷键）
```

- 页内搜索不占页面空间：页面只注册占位文案，关键词由搜索总线持有；
  dock 搜索按钮与 `/` 在顶栏展开 / 聚焦搜索框，收起或切页时清空关键词。
- 当前页面没有页内搜索时 dock 搜索置灰，不做全局搜索兜底。
- 页面分区标签统一用 `PageTabs`，设置 / 团队也不再占用 dock 的分区槽。
- 顶栏右侧的板块切换胶囊可在设置页关闭（`self-agent.page-switcher`），
  与侧栏、`G + 字母`快捷键等价。
- 全局搜索入口只在设置页提供，不占用顶栏与 dock。
- 新增页面按上表决定内容归属，不再另造一套顶栏或搜索框。

### 4.14 团队管理拆成「团队」与「接入」两页

团队管理曾经一页 8 个分区，是全站唯一超过 5 的页面（其它页在 2–5 之间）。
逐分区量过内容高度后确认：最高 809px、其余 295–708px，**没有一个分区超出单屏**，
所以拥挤来自分区数量而不是单个分区的内容量。

按「操作者是谁」拆开，而不是按功能归类：

| 页面 | 分区（按展示顺序） | 操作者 |
| --- | --- | --- |
| 团队管理（`pages/Members.tsx`） | 成员 / 分组 / 共享与审批 / 共享关系图 / 权限矩阵 | 人 |
| 接入与自动化（`pages/Integrations.tsx`） | AI 助理 / 接口密钥 / MCP 令牌 | 程序与模型 |

判据落在 AI 助理：它与 MCP 令牌本质同源（让非人主体操作团队数据），因此与接口密钥
一起构成「凭证 → 通道 → 代理」；若按功能留在团队页，就要解释为什么 AI 助理在人的
页面、MCP 令牌在机器的页面。**概念是「凭证→通道→代理」，展示顺序却是按使用频率**
——AI 助理是唯一有日常动作的分区，所以排第一并作为默认落地分区。

两条对外通道能力不重叠，缺一不可：接口密钥走 HTTP（`X-API-Key`）提交**任务**、
取回 Markdown；MCP 令牌走 MCP 协议调 13 个工具**改组织结构**，并用三档 scope 收窄
（默认只读）。前者是对外产出的唯一出口，后者是团队管理自动化的唯一通道。

两页同为管理员可见，门禁清单收敛到 `state/nav.tsx` 的 `ADMIN_ONLY_PAGES`——
侧栏、顶栏切换器、全局搜索、`G` 序列键都从这一处过滤，避免新增管理员页时漏掉某个入口。

**徽标改由应用壳取数**：侧栏橙色数字原先由团队页 `useReportBadge` 上报，而页面是按需
加载的，从没打开过团队页的用户永远看不到它。现在改用 `GET /api/team/pending-summary`，
在启动与 `app:refresh` 时拉取；计数口径与「点进去看到的条数」一致（待审批共享按
`all_shares` 的可见范围、待入组只算 `can_manage` 的分组）。

### 4.15 多端客户端边界

当前交付形态是 **React Web（完整客户端）+ Flutter 精简手机版（Android 优先）**。
Web 端「协议相关但平台无关」的逻辑已经从页面与 React 中拆到 `frontend/src/client/`：

```text
client/config.ts    API 前缀可配置（Web 默认 /api，其它端可指向远端）
client/sse.ts       增量 SSE 解析器（跨 chunk / CRLF / 多行 data / 注释行，无 DOM）
client/storage.ts   键值存储适配（localStorage / sessionStorage + 内存兜底）
services/           浏览器接线：fetch、Blob、XHR 上传、FormData
state/              React 状态与事件到界面的归并
```

- 这些模块不引入 React，由 `frontend/src/client/*.test.ts` 覆盖；页面不得绕过
  `services/` 直接拼接口地址或直接读写业务存储。
- 完整客户端协议（鉴权、任务 SSE 事件、断线重连、错误体、本地状态归属、Web 到
  原生端的映射）见 [`docs/client-contract.md`](./client-contract.md)。新客户端
  （Flutter / 桌面壳等）按该契约实现，不假设 localStorage、EventSource 或 DOM。
- 为 Flutter 统一 Web / Android / Windows 做过的可行性评估见
  [`docs/flutter-feasibility.md`](./flutter-feasibility.md)：结论是技术上可行但属于
  重写，Web 是最大风险点；当前推荐保留 React Web，Flutter 先覆盖原生端，
  是否统一三端以最小 PoC 的结果决定。
- `mobile/` 已按这个方向落地精简 Android 版（Flutter 3.50）：覆盖登录 / 注册、
  提交任务、SSE 进度、结果、历史，以及技能与知识库的只读浏览；外观支持跟随系统 /
  浅色 / 深色并保存在本机。它复用同一后端与协议契约，但不共享 Web 的 React 组件；
  手机端事件归并在 `mobile/lib/state/task_runner.dart`，API / SSE / DTO 在
  `mobile/lib/core/`。任务在服务端执行，手机端断线只重连、不取消任务。
- 手机端不提供知识库上传 / 删除 / 共享、技能编辑、预设、团队、模型服务等管理功能，
  也不做 iOS / Windows；范围与运行方式见 [`mobile/README.md`](../mobile/README.md)。
- 主题 token 目前仍只在 `frontend/src/theme/` 定义；手机端先用 Material 3 色板
  近似品牌青绿。真正要统一两端视觉前，必须先把色板抽成跨端共享源，否则会分叉。

## 5. 存储职责

| 存储 | 内容 | 不存什么 |
| --- | --- | --- |
| ChromaDB | 文档 chunk、向量、source metadata（含 `kb_id`） | 任务状态、用户偏好 |
| SQLite | 任务 / `task_runs` 尝试记录 / 长期记忆 / 类别映射 / checkpoint / 知识库与共享（`knowledge_bases`、`team_groups`、`team_group_members`、`kb_shares`） | 技能内容、原始文档 |
| `data/skills/` | `SKILL.md` + 附件 + sidecar state | 运行期状态 |
| `data/documents/` | 上传的原文件 | 向量 |
| `data/avatars/` | 成员头像原图（库里只存文件名） | 二进制内容、版本号 |

SQLite 连接统一启用 WAL / `synchronous=NORMAL` / `busy_timeout`；任务尝试按
`task_runs(task_id, attempt_no DESC)` 建复合索引，列表与详情都取最新一次尝试。

账号注销（`DELETE /api/auth/account`）在同一个事务里完成：`tasks`（连带
`task_runs` 级联）、`memories`、`user_preferences`、`api_keys`、`mcp_tokens`、
`auth_tokens`、`auth_email_codes`、`team_group_members`、以该成员为主体的
`kb_shares`、`op_proposals` 全部删除；`knowledge_bases.owner_id`、
`collections.owner_id`、`team_groups.created_by` 改指向最早的管理员（资产转交而不是
删除）。头像文件与这些任务在 `checkpoints.db` 里的检查点随后清理。

## 6. 有意的取舍

- 单 Agent + 多节点工作流，不做 Multi-Agent / Swarm；
- 不做 Web 搜索、代码执行（脚本只保存）；
- 评估指标以可复现、可解释为先，启发式指标只用于发现严重缺陷，
  长文质量明确标注需要人工评价；
- UI 只展示结构化步骤与进度，不展示模型隐藏 Chain-of-Thought。
