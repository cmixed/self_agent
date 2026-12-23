# 变更记录

只追加，不改写历史。记录用户可见或影响交付的改动：日期、改了什么、为什么、
验证方式。具体规范以 [`standards.md`](./standards.md) 为准，设计取舍见
[`design.md`](./design.md)。

## 2026-12-03

### 规范文档

- 新增 `docs/standards.md`：文档优先级、技术栈命令、单一来源表、代码 / 视觉 /
  内容 / 提交标准、文档同步矩阵与交付清单。
- 新增 `docs/design.md`：当前 Mica Alt 材质、颜色三层、组件决策、与 self-web 的
  刻意差异、可达性与回退。
- 新增本文件，作为只追加的变更记录。
- `AGENTS.md` 增加「项目规范（AI 必读）」入口：阅读顺序、文档地图、提交格式、
  交付链与不可破坏的 UI 约束。
- `README.md` 增加「设计说明」速查表与文档入口。

**为什么**：此前的架构规则集中在 `AGENTS.md`，但工程规范、视觉决策与变更历史
没有独立归属，容易散落在提交信息和代码注释里。分层后，规范、设计、历史各有
唯一位置，README 只保留速查。

### 主题材质对齐

- 新增 `frontend/src/theme/cssVars.ts`：把色板翻译成 `--ws-*` 材质角色，
  由 `main.tsx` 在首次渲染前写入 `:root`，主题切换时由 `useUiPreferences` 重写。
- `theme/config.ts` 增加 `ACCENT` / `FONT_MONO` / `CAPABILITY`，补齐 Button 的
  默认体、文字与 hover 色，开启 `fontFamilyCode`；共享关系图的能力色移入色板，
  `ShareGraph.tsx` 不再写裸 hex。
- `index.css`：
  - 侧栏 / 顶栏改为半透明 chrome + 顶受光 + 一线接缝，去掉硬边框；
  - 卡片统一 `--ws-surface-card` + rim，hover 才挂 `backdrop-filter`；
  - 底部浮坞改为 16px 托盘 + 38px 浅键，分隔线两端淡出；
  - tabbar / 分类 / 共享胶囊 / 板块切换去掉整圈彩色边框，选中改为实心渐变；
  - 品牌 logo、弹窗、抽屉、遮罩、登录卡阴影全部 token 化；
  - 数字 / ID / 键帽改用 `--ws-font-mono`；
  - 增加 `prefers-reduced-transparency` 不透明回退。
- 清理 `index.css` 中的裸色值（`#fff`、`#fa8c16`、`#000`、`#f5f5f5` 等），
  改用 `--ws-*` 或 AntD 语义变量。

**为什么**：主题此前只完成了「换色」，材质仍停留在第一批移植：硬边框、
999px 胶囊、缺少单一句柄层。对齐 self-web 的「体 + 顶受光」后，深浅两套主题
的层级一致，组件也不再各自写 `color-mix`。

### 质量门禁

- `frontend/package.json` 增加 `check` / `check:fix` 脚本。
- 新增 `frontend/src/theme/cssVars.test.ts`：校验深浅 token 完整、强调色不同、
  实心态为渐变，并比对 `index.css` 兜底与 `cssVars.ts` 是否同值。
- 修复 `PageTabs.tsx`、`ShareGraph.tsx`、`Members.tsx` 的既有格式问题。
- `.github/workflows/quality.yml` 增加 `frontend` job：`npm ci` →
  `npm run check` → `npm test` → `npm run build`，并把 `frontend/**` 加入触发路径。

**验证**：

```text
cd frontend && npm run check && npm test && npm run build   全通过
```

后端未改行为；本次不涉及 AgentState、Graph 拓扑、API 协议或数据表。

### 前端加载与布局稳定性

- 登录门改为「有令牌 + 缓存用户就先放行」，`fetchMe` 后台校验；校验阶段渲染
  与外壳同形的 `AppBootSkeleton`，不再先闪全屏 spinner 再整块换壳。
- 懒加载 / 叠加视图占位从 40vh 居中 spinner 改为与页面同构的 `PageSkeleton`
  （标题行 + 两张卡）。
- 数据页首帧进入加载态（History / KnowledgeBase / Providers），空态只在
  「已加载且为空」时出现，不再先闪「还没有数据」。
- 工作台预设骨架按 6 个槽位渲染，并等「预设 + 最近任务」都就绪后再决定
  「上次任务」首槽；「你的资料」用同尺寸指标条占位，「最近任务」预留 4 行，
  侧栏模型区固定 32px 高。
- `PageContainer` 改用 `useLayoutEffect` 找 dock 槽位，不再先把页面操作画在
  内容区再搬到底部；隐藏页面不再往 dock 注入操作。
- 页面改为**访问后常驻**（`visited`）：切走只隐藏，回来不重建、不重新请求，
  滚动位置按页面分别保存与恢复；回到工作台时静默刷新资料 / 类别 / 最近任务。
- 新增 `PageActivity` / `usePageActive` / `usePageActivated`：搜索注册、`PageTabs`
  数字键、顶栏刷新、dock 操作只属于当前活跃页，避免隐藏页重复注册。
- 预设缓存增加订阅：预设页增删改后，常驻的工作台立即同步，不再需要重新挂载。
- `TaskRunProvider` 不再每秒 `setState`：只保存 `startedAt`，已用时由
  `useElapsedSeconds` 在读取它的组件内计时，页面隐藏时暂停。
- 侧栏菜单悬停时预热目标页 chunk（`PAGE_IMPORTS`）。

**为什么**：切页时的「组件动来动去」主要来自两类结构性问题——首帧先渲染错的
中间态（空态 / spinner / 3 个骨架），以及切页时整页卸载重建。前者用等高的加载态
和骨架解决，后者用页面常驻 + 活跃态门控解决，顺带把每秒一次的全局重渲染拆掉。

**验证**：

```text
cd frontend && npm run check    通过（90 files）
cd frontend && npm test         148 passed（新增 PageActivity / useElapsedSeconds）
cd frontend && npm run build    通过
```

未触碰 AgentState、LangGraph 拓扑、API 协议与数据表；后端无行为变化。

### 性能：预加载、资源缓存与后台任务

- 首屏有令牌时立即预热默认工作台 chunk（`main.tsx`），与鉴权 / 壳渲染并行。
- 应用壳空闲后分两批预热页面 chunk：先知识库 / 预设 / 任务历史，再补其余页面；
  同时预取类别、文档、知识库列表。
- 顶栏板块切换、全局搜索结果 hover / focus 预热目标页；任务行、文档行、技能卡
  hover 预热详情 / 阅读器叠加视图。
- 新增 `services/resourceCache.ts`：文档 / 类别 / 知识库列表 single-flight +
  短 TTL；上传、删除、移动文档、改类别、知识库 / 共享 / 分组成员变更后统一失效。
- `TaskRunProvider` 在标签页隐藏时暂停轮询，回到前台立即补一次；任务历史与
  工作台「最近任务」只在页面活跃时响应 `tasksVersion`，隐藏期间不请求。
- 后端启动后后台线程预热 Embedding 模型（`EMBEDDING_WARMUP`），工厂加锁避免
  预热与首请求重复加载；原文输出的自动检索也改为在线程中构造 RAG Tool。
- SQLite 连接启用 WAL / `synchronous=NORMAL` / `busy_timeout`，新增
  `task_runs(task_id, attempt_no DESC)` 复合索引。
- 增加 gzip 中间件（`minimum_size=1024`，默认排除 SSE）。

**为什么**：页面常驻与骨架屏解决的是「切页抖动」，但首屏 chunk、跨页面重复
请求、后台轮询和首次检索仍会拖慢感知速度。预取按「首屏 → 空闲 → 意图」分层，
避免一次性抢带宽；资源缓存用写后失效 + 短 TTL 控制陈旧风险；后端把模型加载与
SQLite 读写从关键路径移开。

**验证**：

```text
cd backend && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 659 passed；前端 152 passed。未触碰 AgentState、LangGraph 拓扑与 API 协议。

### 性能：上下文拆分、检索缓存与流式正文

- `TaskRunProvider` 拆成 `TaskList` / `TaskForm` / `TaskDraft` / `TaskRunState` /
  `TaskActions` 五组上下文，并用 `useMemo` 稳定每组值；侧栏、设置、任务历史、
  详情页不再跟着每条写作事件重渲染。`useTaskRun()` 保留为合并兼容入口。
- `Retriever` 增加短 TTL LRU 检索缓存（`RETRIEVAL_CACHE_TTL_SECONDS`，默认 60s；
  `RETRIEVAL_CACHE_MAX_ENTRIES`，默认 64）。key 含 query、top_k、冻结范围、
  Embedding 签名与 `ChromaStore` 写入版本；文档新增 / 删除 / 元数据更新后
  version 自增，旧结果失效。缓存返回副本。
- 新增 `chat_stream`：OpenAI 兼容 Provider 解析 SSE 正文增量，`stream_options`
  被拒绝时去掉后重试；端点不支持流式时回退非流式。思考内容不并入正文。
- Writer 在 SSE 任务中使用流式；TaskService 合并约 80 字 / 50ms 后推送
  `writer_token`，章节完成 / 失败 / 取消时前端清空实时草稿。非流式 Provider
  仍一次性交付全文，事件结构不变。
- 设置页 / 任务页在运行中展示当前章节的实时草稿，最多滚动 180px。

**为什么**：P2 不改变最终内容与 Agent 拓扑，只减少无关渲染和重复检索，
并把长章节的等待变成可见的逐步输出。检索缓存用完整 key + 写版本失效避免
「旧资料混进新结果」；流式只传正文，不改变校验与最终整合。

**验证**：

```text
cd backend && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 667 passed；前端 155 passed。新增检索缓存、流式 Provider、上下文拆分与
实时草稿归并测试。

### 性能：Writer 按章选资料，减少每章重复上下文

- 新增 `app/agents/section_context.py`：Writer 每章只注入与本章标题 / 要点最
  相关的检索资料（词面 2-gram 覆盖率打分，至多 3 条，无命中退回全集）。
  确定性、不调用模型，避免为裁剪额外付费。
- 新增 `format_context_subset`（`app/rag/tools.py`）：只输出子集条目，编号
  沿用 `dedupe_documents` 全集位置，与 Validator 越界检查、最终「参考来源」
  和 `sources` 严格一致，裁剪不制造悬空引用。
- 写作预算 `source_chars` 仍按全集计算（保守方向）；技能结论无章节归属信号，
  不做按章切分，避免丢失写作依据。

**为什么**：Writer 原本每章注入全部检索资料，实测 6 章累计重复约 1.6 万字，
是每章输入中占比最大的一块。按章选资料把这块降到约 4 千字，直接减少模型
输入 token 与 prefill 开销；不动 Agent 拓扑与 State，风险集中在生成质量，
故保留「无命中退回全集」与全集编号两道保险。

**验证**：

```text
cd backend && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 671 passed（新增 `test_section_context.py` 4 例）；前端 155 passed。
实测典型场景 6 章检索注入从 15804 字降到 4219 字（-73.3%）。

### 修复：首屏主题闪烁

- `frontend/index.html` 的内联预主题脚本此前只设 `data-theme`，没有首屏底色，
  CSS 加载前是浏览器白底，深色主题会先闪一下白屏。
- 同时 `system` 模式被当成 dark（`mode !== 'light'`），与 `useUiPreferences`
  的 `resolvedMode` 不一致：跟随系统且系统为浅色时，首屏深色 → JS 就绪后跳浅色。
- 内联脚本改为：按 `prefers-color-scheme` 解析 system，写入 `data-theme`、
  `color-scheme` 与 html 纯色底色（与 `--ws-bg` 同值），CSS 加载后由 body 渐变接管。

**为什么**：骨架屏解决的是「形态切换」的跳动，但首屏白底发生在 CSS 之前，
骨架还未渲染，只有内联脚本能覆盖。两处都在首帧修复，无需 JS 参与。

**验证**：

```text
cd frontend && npm run check && npm test && npm run build
```

前端 155 passed；构建产物 `dist/index.html` 已确认内联脚本含 system 解析与底色。

### 修复：页面懒加载骨架与实际内容形态对齐

- 用户反馈：切到预设任务/工作台时，骨架是「一条标题 + 两张等高卡」，
  实际内容却是「创建任务大卡 + 一行三张预设卡」，形态与高度对不上。
- `PageSkeleton` 增加 `page: PageKey` prop，按四类形态渲染：workspace
  （创建卡 + 三预设卡）、knowledge（左栏 + 右表格）、list（工具栏 + 表格）、
  settings（窄表单列）。`App.tsx` 的页面 Suspense fallback 传目标页 key。
- 骨架块全部走 `--ws-surface-card` / `--ws-rim` / 布局变量，无裸色值；
  900px 以下预设卡改两列、知识库改单列。

**为什么**：上一批骨架只做了「标题行 + 两卡」的通用形态，能消除 spinner 跳动，
但各页面真实结构差异大，仍然在替换瞬间跳高度。形态对齐后才能消除这类抖动。

**验证**：

```text
cd frontend && npm run check && npm test && npm run build
```

前端 155 passed；构建通过。

### 优化：九页骨架屏逐一适配真实布局

- 首轮骨架只分四类，团队管理等带分区页仍是「工具栏 + 表格」，缺 PageTabs
  占位，替换瞬间内容区上下错位。
- `PageSkeleton` 改为九个专属组件，按 `page` key 精确分发：workspace /
  knowledge / presets / history / skills / memory / team / providers / settings。
  分区页（presets/history/skills/memory/team/settings）骨架含 tabbar 占位；
  team 用五项宽标签、skills 用两列技能卡网格、knowledge 保持左栏右表。
- 新增 `.sk-tabs` / `.sk-tab` / `.sk-card--panel` / `.sk-skill-grid` 等样式，
  全部走 `--ws-*` 角色；600px 以下网格降为单列。

**为什么**：骨架的价值在「占位形态 ≈ 真实形态」。四类分组对简单页够用，
但带分区的页面缺 tabbar 占位会直接错位，必须逐页对齐。

**验证**：

```text
cd frontend && npm run check && npm test && npm run build
```

前端 155 passed；构建通过。

### 新增：资料集容器与成员权限矩阵

- 数据层：`collections` / `collection_kbs` 两张表（幂等建表，无数据迁移）。
  资料集只聚合知识库、提供批量授权入口，**不进能力结算**。
- 后端：新增 `CollectionRepository` / `CollectionService` 与
  `/api/collections*` / `/api/access/matrix`。批量授权展开成组内每库一条普通
  `kb_shares`，沿用 `create_share` 的审批流与并集语义；权限矩阵按成员返回
  「库 × 文档 × 能力」视图，写入仍走既有共享接口。
- 前端：知识库页加第三分区「资料集」（建集 / 加库 / 批量授权 / 逐库撤销），
  团队管理页加第六分区「权限矩阵」（选成员 → 逐行勾选 → 一次提交）。
- 拖拽 / 复杂批量编辑未做：提交按库逐条调用，失败逐条反馈，不回滚已成功项。

**为什么**：原来给同一成员配不同文件的不同权限要反复开共享对话框；资料集
把"库集合"变成可批量授权的单元，权限矩阵把"一个人能访问什么"收在一张表里。
两者都不改 `Access` 结算逻辑，避免继承树带来的隐式授权与撤销歧义。

**验证**：

```text
cd backend && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 677 passed（新增仓储 3 例 + API 3 例）；前端 155 passed；构建通过。

### 新增：MCP 接口让外部 AI 客户端管理成员与分组

- 项目已声明 `mcp>=2.3.0` 依赖但从未使用；本次落地为 stdio MCP Server
  （`app/mcp/server.py`，2.x 中 `FastMCP` 已改名 `MCPServer`）。
- 新增 `mcp_tokens` 表与签发/吊销 API：三档 scope（`read` 默认 /
  `group:write` / `member:write`），写权限自动包含只读。令牌只存摘要，
  所属成员即身份，可见范围照旧按成员结算，不因 AI 调用而放宽。
- 10 个工具：只读 4 个、分组写 5 个、成员导入 2 个（预览+确认）。
  全部薄封装既有 service，不重写业务逻辑。
- 成员导入同时支持「批量建账号」与「批量把已有成员拉入分组」：
  preview 返回计划与 TTL token 不写数据，confirm 一次性消费后逐条执行，
  不回滚已成功项；随机口令只在确认结果返回一次。
- 错误统一用 `ToolError` 抛出：MCP 2.x 会把普通 `ValueError` 包装成
  通用错误，模型看不到「缺少 group:write」的原因。

**为什么**：用户希望外部 AI 客户端代管团队分组与成员导入。用专用令牌
+ scope 而非复用无 scope 的 API Key，避免管理员密钥明文存进客户端配置
后等于交出全权限；两段式导入让 AI 必须把计划念给用户确认后才写入。

**验证**：

```text
cd backend && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 684 passed（新增 7 例 MCP 测试）；前端 98 文件 check/build 全过。

**实测**：用官方 client SDK 起 stdio 子进程跑通全链路——whoami → 建组 →
成员导入预览 → 确认（建账号并入组）→ 查组成员/组详情/成员。

### 修复：团队页七个标签溢出裁切，深色复选框不可辨

- 新增「MCP 令牌」后团队页共 7 个标签，1440 宽下总宽超出容器约 20px，
  横向滚动使首个「成员（1）」左缘被切掉（深浅两色都复现）。
  把「对外接口密钥」缩短为「接口密钥」，总宽回落到容器内，首项完整。
- 深色下 antd 复选框默认边框与底色过于接近，未选中项几乎看不见。
  用 `html[data-theme='dark'] .ant-checkbox-inner` 提到 `--ant-color-text-tertiary`；
  必须用主题属性选择器，因为 antd 样式运行时注入、顺序在后，同特异性会覆盖。

**验证方式**：Playwright + Chromium 真实登录截图，覆盖深浅两色、七个标签、
签发弹窗与复选框；并用真实 DeepSeek Key 跑一次 `brief + 不检索` 最小任务
（completed，107 字，模型如实标注「未提供检索资料，仅依据通用知识作答」）。

```text
cd frontend && npm run check && npm test && npm run build
```

前端 155 passed；构建通过。

## 2026-12-08

### 团队操作提案（AI 助理）

- 新增 `op_proposals` 表与 `app/memory/team_assistant.py`：提案是**一次性**的，
  `status` 只能从 `pending` 流转一次，执行后不可重放，因此不建去重表。
- 新增 `app/services/team_assistant_service.py`：把一句自然语言指令翻译成
  **声明式操作计划**，逐条做业务校验后交给人工审批；`confirm()` 再逐条调用
  既有 `GroupService` / `KnowledgeService` / `CollectionService` 执行——权限仍由
  `access.py` 结算，AI 拿不到绕过权限引擎的路径。
- 新增 `app/api/team_assistant.py` 五个端点：`plan` / `proposals`（列表、单个）/
  `confirm` / `reject`。`plan` 与 `confirm` 刻意分成两个请求，把「人必须先看
  一眼」写进协议。
- 版本新增前端第 8 块分区「AI 助理」（`TeamAssistantPanel`）：一句话输入 +
  逐条方案卡片（类型、目标、变更前 → 后、不可执行原因）+ 单条勾选 + 全选 /
  清空 / 全部驳回 + 逐条执行结果。执行后方案转只读留痕。

**为什么**：系统此前只有两条「AI 改团队」的路径——表单 CRUD 和面向外部
客户端的 MCP 工具。后者虽然有两段式确认（preview token → confirm），但审批
发生在**外部 AI 对话里**，界面看不到、也无从批准。团队管理是权限敏感面，
需要一条「AI 只提案、人在系统里点头」的正规通路。

### 实现中踩到并修掉的四个真实问题

- **模型输出不是纯 JSON**：`json_mode` 不保证纯 JSON，实测 DeepSeek 仍会带
  `## 操作计划` 标题和 ```` ```json ```` 围栏。改为自己从输出里抠 JSON 主体，
  并加一次追问重试；连花括号都找不到才判失败。
- **字段名与枚举不走契约**：模型写 `op` 而不是 `kind`、把成员写成 `member`、
  角色写「编辑者」。在 schema 的 `before` 校验里做同义归并（别名 + 大小写 +
  中文角色），未知操作类型落到「不可执行」而不是让整份方案解析失败。
  原则是**契约宽、校验严**。
- **同批依赖被误判**：「先建组、再加人」时第二条在预览阶段组还不存在，
  会被判「分组不存在」；「先加人、再改角色」同理。`_Index` 增加
  `draft_groups` / `draft_members`，让同一份计划内的条目互相可见。
- **标签栏第 8 块导致胶囊挤压**：`.tabbar__tabs` 有横向滚动兜底（首项不会被裁），
  但三枚状态胶囊会挤占标签空间。窄屏（≤1500px）隐藏「成员」「待入组」——
  数字在标签上已有；「待审批」保留，因为它承载待办语义。

**验证方式**：

```text
cd backend  && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 700 passed（新增 `tests/test_team_assistant_api.py` 18 项，覆盖：出方案不写
业务数据、对象不存在 / 越权 / 已在组内标不可执行、只执行勾选条目、重放 409、
目标被删后落 partial、驳回无副作用、他人提案 403、过期拒绝、授权按能力档位
落地、Markdown 围栏与字段别名容错、追问一次后成功、两次失败才报错、
同批新建组与同批加入成员的改角色）。

前端 155 passed，构建通过。

另用**真实 DeepSeek Key** 走完整链路（真实 uvicorn + HTTP）：指令
「新建「视觉理解组」，把陈思远和林晓加进去，两人都是编辑者」→ 方案 5/5 可执行 →
确认前组不存在 → 确认后 `applied`，5 条全成功 → 复核陈思远、林晓均为编辑者 →
重放返回 409。Playwright 截图覆盖深浅两色与执行前后两态。

### 顶栏与标签栏收紧

- **说明文字精简**：九个页面的顶栏说明统一压到 30 字以内，团队页从 39 字到
  16 字（「成员、分组、共享与权限集中管理。」）。
- **修掉右侧图标被裁**：`.app-header-right` 与 `.page-switcher` 补
  `flex: 0 0 auto`。此前它们可被压缩，说明文字一长，九个页面图标就会被挤到
  裁切（齿轮被切掉一半）。现在说明是唯一的让位方，超长时省略。
- **删掉重复的状态胶囊**：标签栏原先三枚胶囊里，「成员 9」「待审批 2」与标签
  文字「成员（9）」「共享与审批（2）」完全重复。只保留「待入组 N」（标签上没有
  这个信息），为 0 时不渲染。
- 标题与说明的间距从写死的 `12px` 收到 `--ws-space-2`，视觉上更像一组。

**为什么**：八块分区加入后，顶栏和标签栏同时到临界点。用户反馈的两张截图
（标签栏挤压、右侧图标容不下）是同一个根因：可伸缩的一方没被指定为唯一的
让位方，于是宽度不够时大家一起挤，最后裁到不该裁的元素上。

**验证方式**：Playwright 在 1440 / 1280 / 1100 三个宽度实测——
`descScroll == descClient`（说明完整未裁）、`.page-switcher` 恒为 292px 完整、
`.tabbar__tabs` 的 `scrollWidth == clientWidth`（不溢出）。前端 155 passed，
`npm run build` 通过。

### 待办数改由标签内角标承载

上一节把三枚胶囊收成一枚「待入组 N」，本次再收一层：胶囊全部撤掉，改为在对应
标签上挂橙色角标。

- **`共享与审批` 带待审批数、`分组` 带待入组数**，均只在 >0 时出现。原来
  「待入组」胶囊离「分组」分区很远，点它只是跳转，位置与语义都对不上；挂到
  标签上后，「哪里有待办」和「去哪里处理」是同一处。
- **两类数字用两种视觉**：灰体括号 `（3）` 是板块内容量（跟随文字色、
  `opacity: .72`），橙色角标 `3` 是「有 N 件等你处理」（语义色、不透明）。
  同一标签上出现两个数字时不会混淆。
- **右端彻底空出来**，给 8 块分区腾出约 90px；窄屏密度模式（≤1200px 收图标、
  短标签 `min-width: 76px`）因此保留但仍必要——实测 1100 档放回图标仍溢出 97px。
- 选中态标签是实心青绿渐变，淡橙底会被吃掉，角标在选中态改用米白底 + 深橙字。

**为什么**：全局徽标（侧栏 / 顶栏切换器）已经用橙色数字提示「团队有几件事」，
但页内看不出「是哪一类事」。角标把这件事补到分区粒度，且不增加任何新元素——
只是把原来重复的文字计数换成有语义的位置提示。

**验证方式**：Playwright 在 1440 / 1280 / 1100 三档实测 `.tabbar__tabs` 的
`scrollWidth == clientWidth`（溢出 0），`.tabbar__extra` 已不存在；浅深两色截图
确认角标在普通态与选中态均清晰。前端 155 passed，`npm run build` 通过。

### 团队管理拆成「团队管理」与「接入与自动化」两页

上一节的收尾还是「8 个分区怎么塞得下」，本次改的是分区数量本身。

- **8 个分区 → 5 + 3**。团队管理保留成员 / 分组 / 共享与审批 / 共享关系图 /
  权限矩阵；新增「接入与自动化」承载接口密钥 / MCP 令牌 / AI 助理。
- **切分口径是「操作者是谁」**：人点界面留在团队页，程序与模型归接入页。
  AI 助理与 MCP 令牌本质同源（让非人主体操作团队数据），因此与接口密钥一起
  构成「凭证 → 通道 → 代理」。
- **抽组件**：接口密钥分区从 1602 行的 `Members.tsx` 抽成 `components/KeysPanel.tsx`，
  页面持有清单（列表与「接口密钥（N）」计数共用一份数据），面板只管交互。
- **徽标改由应用壳取数**：新增 `GET /api/team/pending-summary`，启动与
  `app:refresh` 时拉取。此前这个橙色数字由团队页上报，而页面是按需加载的，
  **从没打开过团队页的用户永远看不到它**——这是拆页顺带修掉的真缺陷。
- **撤掉 `tabbar--dense`**：它是为 8 个分区加的补丁（≤1200px 收图标、短标签压到
  76px）。5 个分区落在常态内后不再需要，`PageTabs` 的 `className` 与骨架屏
  `Tabs` 的 `wide` 一并清理。
- **管理员门禁收敛**：`state/nav.tsx` 新增 `ADMIN_ONLY_PAGES`，侧栏、顶栏切换器、
  全局搜索、`G` 序列键从同一处过滤，避免再加管理员页时漏掉某个入口。

**为什么**：逐分区量过内容高度（1440×900）——最高 809px，其余 295–708px，
没有一个分区超出单屏。拥挤是分区数量造成的，继续调标签宽度只是给症状做局部处理。

**验证方式**：

```text
cd backend  && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 705 passed（新增 `tests/test_team_pending_api.py` 3 项：只计能处理的共享、
只计 `can_manage` 分组的入组申请、无待办时为 0）。前端 155 passed，构建通过。

Playwright 在 1440 / 1280 / 1100 三档实测：两个页面标签栏溢出均为 0，
团队页滚出 5 个分区、接入页 3 个分区且右端无胶囊；**停在首页不点团队页**时
侧栏徽标直接显示 3（旧实现此时为无）；用普通成员令牌实测，侧栏只剩 8 项，
团队管理与接入与自动化入口均不出现。截图存于 `vis_shots/split-*.png`。

### 接入页分区改为「AI 助理 / 接口密钥 / MCP 令牌」

- **顺序按使用频率排，不按概念层次排**。三者概念上是「凭证 → 通道 → 代理」，
  但 AI 助理是唯一有日常动作的分区（提指令、审批、看历史），另两个配好就不动。
- **默认落地分区从接口密钥改为 AI 助理**：否则每次进入该页都先看到一张不会变的
  密钥表格。

顺带把「为什么两条对外通道都要留」写进 `docs/design.md`：接口密钥走 HTTP 提交
**任务**、取回 Markdown；MCP 令牌走 MCP 协议**改组织结构**，能力不重叠。MCP 令牌
之所以要 scope 而密钥不要，是因为改组织结构的破坏力大于生成内容——一条错误的共享
会静默扩大访问面，写坏的文章只是重写一次。

**验证方式**：Playwright 实测分区顺序为 AI 助理 / 接口密钥（3）/ MCP 令牌，
AI 助理默认选中，溢出 0；前端 155 passed，`npm run check` 通过。

### 统一接口密钥与 MCP 令牌两个面板

两块都在做「签发一份凭证给外部主体」，但长成了两种样子。

- **新增 `components/ConfigSample.tsx`**：说明 + 可复制代码块，**默认收起**。
  常驻展开会把表格挤出首屏（MCP 的 JSON 有 10 行），而用户进这一页多数是看列表
  或吊销，不是抄配置。复制入口固定在每块标题行右侧，不随内容长度漂移。
- **明文展示统一**：令牌原来用 `TextArea` 要手动全选，改成和密钥一样带复制按钮；
  按钮统一「我已保存」、标题统一「…已签发」。
- **消息提示统一**：`McpTokenPanel` 从 antd 静态 `message` 改为 `App.useApp()`。
  全仓只有它和 `ErrorNotice` 用静态方法，前者会导致弹窗脱离主题上下文。
- **补上令牌的「最近调用」列**：后端 `McpTokenOut.last_used_at` 早就返回了，
  界面一直没显示——与密钥表格缺了一列。
- **动作文案统一为「签发」**：原来密钥叫「新建密钥」、令牌叫「签发令牌」。

配置示例的内容也补全了：密钥给出可直接跑的 curl（`POST /api/v1/tasks` +
`X-API-Key`），令牌给出完整 JSON（含 **`cwd` 必须指向 backend 目录**——不写会在
客户端报找不到 `app` 包，这是照抄命令时最常见的坑）。

**不合并成一个面板组件**：一个有 scope 勾选、一个没有，列也不同，抽公共骨架会让
一半字段靠 props 注入，成本高于两个实例的重复量。

**验证方式**：Playwright 实测两块表头均为「名称 / 状态 / 创建时间 / 最近调用 / 操作」
（令牌多「权限」），配置示例默认收起时表格回到首屏，展开后深浅两色代码块对比度正常；
前端 155 passed，`npm run check` / `npm run build` 通过。

### 骨架屏按实测尺寸重做，消除切换时的跳位

之前骨架是「自己另定一套尺寸」：标签固定 72px 宽、26px 高，表格行之间留 8px 间距，
占位块与卡片同色。而真实的标签栏是 `flex: 1 1 0` 均分、标签 34px、行与行紧贴、
占位块比卡片面深一档——两套尺寸导致骨架与真内容完全错位，替换时整块往下跳。

- **先量后改**（1440×980）：标签栏 44、标签 34 且均分、卡片内边距 20（small 12）、
  卡片头部 56（small 38）、表头 47/43、行高 69/55/49、行间距 0、标签栏到卡片 32。
- **标签条改为 flex 均分**：`flex: 1 1 0` + `height: 34px`，宽度由容器算，与真实一致。
- **占位块改用 `--ws-chip`**：原来和卡片同用 `--ws-surface-card`，同色导致结构看不出来。
- **表格行内加单元格短条 + 1px 外框**：整行一块同色时分不清行与表头。
- **接入页骨架改成面板形态**（说明 + 输入框 + 示例 + 主按钮 + 空状态）：该页默认落在
  AI 助理，不是表格，原来画成表格是整块换形。
- 去掉 `.page-skeleton` 的 `padding-top: 4px`（真实内容没有这段偏移）；
  顺手清掉 `sk-card--panel` / `sk-toolbar` / `Tabs` 的 `wide` 参数等死代码。

**验证方式**：Playwright 用路由拖住页面模块以捕捉骨架态，逐项对比骨架与真实布局：

| 页面 | 标签栏 | 标签宽 | 面板高度（骨架 vs 真实） | 内容底部（骨架 vs 真实） |
| --- | --- | --- | --- | --- |
| 团队管理 | 44 = 44 | 221 = 221 | 708 = 708 | 864 = 864 |
| 任务历史 | 44 = 44 | 221 = 221 | 701 = 701 | 857 = 857 |
| 接入与自动化 | 44 = 44 | 371 = 371 | 234 / 212 | 520 / 518 |

团队与历史两页已零偏差；接入页面板内部高 22px（AI 助理卡的内容块高度随文案变化），
整体底部差 2px，切换时不产生可见跳动。前端 155 passed，`npm run check` / `build` 通过。

### 补齐知识库 / 模型服务 / 设置三页的骨架对齐

上一轮只校准了团队、历史、接入三页，其余三页仍有明显偏差：

- **知识库**：骨架漏掉了标签栏下方的 `StatStrip` 指标条（75px），导致所有卡片
  起点早了 91px；左栏列宽按 260 写，实测 248；右栏两张卡真实是**紧贴**的
  （247 + 511 = 758），骨架留了 16px 间距；右卡卡头与表头之间还有筛选条与说明，
  骨架缺这一段，右卡矮了 182px。
- **模型服务**：漏掉顶部「当前使用」提示条（97px），卡片起点早了 113px；
  卡片有 56px 卡头，骨架没有；行高应为 43（不是 55）。
- **设置**：骨架写死 `max-width: 720px`，真实页面是 1080；分区是 5 个不是 4 个。

按实测重排后三页全部对齐：

| 页面 | 卡片高度（骨架 / 真实） | 内容底部 |
| --- | --- | --- |
| 知识库 | 334 + 258 + 511 + 249 / 同值 | 1007 / 1007 |
| 模型服务 | 339 / 340 | 715 / 716 |
| 设置 | 216 + 146 / 同值 | 534 / 533 |

**对齐的目标是锚点，不是像素**：标签栏位置、第一张卡起点、表头位置必须准（决定
用户视线落点）；卡片内部的行数与文案高度随数据变化，骨架预知不了，按当前数据
硬编码反而会在数据变少时把内容往上弹。

**验证方式**：Playwright 拖住页面模块请求以稳定骨架态，逐项量盒子对比。
注意骨架挂在 `.app-layer` 里、不在 `.page-container` 内，探测时按这个找根。
前端 155 passed，`npm run check` / `build` 通过。

## 补齐工作台与预设任务两页的骨架对齐

**变更**：八页骨架全部按实测重建。PageSkeleton 新增 `SectionHead`（对应真实
`Section` 的标题 + 说明 + 右侧操作行，高 28）、Tabs 的 `extra`（对应
`.tabbar__extra` 状态胶囊）、`sk-pipeline` / `sk-idle-grid` / `sk-entity-grid`；
删除 `sk-section-title` 与预设页的 `sk-preset-grid` 覆盖。

**原因**：这两页此前从未实测，偏差比前六页更大——

| 页面 | 问题 |
| --- | --- |
| 工作台 | 骨架只画到预设卡就结束，底部「执行流程 + 资料 / 最近任务双卡」（约 300px）切换时整块长出来；标题行用 16px 单条，真实是 28px 的标题 + 说明 + 操作行；预设卡真实 366×107 两行 6 张，骨架是 132px 单行 3 张 |
| 预设任务 | 网格画在卡片**外面**，还多垫了一块 66px 的说明面板；标签栏没画右端三个状态胶囊，标签因此均分满宽（真实标签区只有 878px） |

**顺带修掉两个横向问题**：

- `.page-skeleton` 的 `min-height: 60vh`（588px）比预设页真实内容（466px）高，
  切换时内容整体上跳 122px。改为不设下限，兜底骨架 `ListFallback` 自己声明。
- `sk-line--desc` 写死 324px，1100 档把标题行撑破（实测溢出 75px）。定宽占位条
  改用 `flex: 0 1 <宽>`；标题条相反加 `flex: 0 0 auto`，否则在窄卡里被压成细线。

**验证方式**：Playwright 实测八页内容底部偏差均在 2px 以内（工作台 1034 / 1035，
预设任务 544 / 546）；1440 / 1100 两档横向溢出均为 0，深浅两色截图确认结构可读。
前端 155 passed，`npm run check` / `build` 通过。

## 修掉大屏下骨架屏偏左、替换时向右跳

**变更**：`PageSkeleton` 外层补上与 `PageContainer` 同构的 `.page-container`，
并按 `theme/config.ts` 新增的 `PAGE_MAX_WIDTHS[page]` 限宽；七个页面里各自写死的
`PAGE_MAX_WIDTH` 字面量改为取自同一份映射，`PageContainer` 的默认值也改成
`LAYOUT.pageMaxWidth`。

**原因**：骨架此前直接挂在 `.app-layer` 下、不限宽，而真实页面是
`.page-container { max-width; margin: 0 auto }`。视口宽于限宽（>1200）时骨架贴左铺满、
真内容居中，替换瞬间整块右移。此前只量了 1440 / 1100 两档的**纵向**偏差与横向溢出，
没有量左边缘，因此漏检；窄屏下两者宽度本来就等于容器宽，问题不显形。

**验证**：新增 `PageSkeleton.test.tsx`（10 页 + 兜底共 11 例），断言骨架根节点带
`page-container` 且 `max-width` 与 `PAGE_MAX_WIDTHS` 一致——限宽从此同源，不会再漂。
前端 166 passed，`npm run check` / `build` 通过。

## 共享关系图改为「知识库 → 分组 → 成员」

**变更**：`ShareGraph` 的列序从「成员 / 分组 / 知识库」镜像为「知识库 / 分组 / 成员」。
列序抽出 `COLUMN_ORDER` 作为唯一来源（此前顺序散在 `COLUMN_LABELS`、`COLUMN_X`、
`layout` 的 `xs` 与 `for` 循环四处）；连线改为按「哪边在左」决定起止侧与贝塞尔控制点方向。

**原因**：管理员看这张图要回答「这个库给了谁」，起点应当是被分享的库。按人打头，
得从右侧逐个节点追线才能拼出一个库的可见范围。镜像后共享边的数据方向（主体 → 库）
与视觉左右相反，固定「source 右边缘 → target 左边缘」会把曲线从节点外侧兜回穿过节点，
因此端点侧必须由坐标决定。

**箭头方向**：统一指向接收方——共享边画成「库 → 主体」（读作「这个库给了谁」），
成员边画成「人 → 组」（读作「谁在这个组」），悬停提示同步改成「库 → 主体」。

**验证**：Playwright 实测 1600×1000，表头 x 依次 132 / 482 / 832（知识库 / 分组 / 成员）；
8 条共享边起点 x=252（库右边缘）、终点 x=362（分组左边缘），箭头朝右落在接收方；
9 条成员边起点 x=712（成员左边缘）、终点 x=602（分组右边缘）；采样 8 条共享曲线各 19 点，
**穿节点 0 处**。前端 166 passed，`npm run check` / `build` 通过。

## 2026-12-09

### 第三方库升级到最新版本

**变更**：

- 后端（`backend/uv.lock`）：FastAPI 0.166、LangGraph 1.3.0、LangChain Core 1.9.2、
  Pydantic 2.14.4、pydantic-settings 2.16.4、torch 2.15.0、transformers 5.27.0、
  sentence-transformers 6.3.0、pypdf 7.3.1、onnxruntime 1.32.0、httpx 0.29.0、
  Starlette 1.10.0、pytest 9.2.0、pytest-asyncio 1.5.0、ruff 0.17.6。共更新 146 个包。
- 前端（`frontend/package.json` / `package-lock.json`）：antd 6.7.3、React / React DOM
  19.3.1、TypeScript 7.0.2、vite-plus 1.10.0（内置 Vite 8.4.2 / Vitest 5.1.2 /
  Oxfmt 0.82 / Oxlint 1.97 / tsrs 7.1）、@vitejs/plugin-react 6.3.1、
  @types/react 19.3.3。
- `vite` 的 npm alias 与 `overrides` 同步到 `@voidzero-dev/vite-plus-core@8.4.2000`，
  与 vite-plus 1.10.0 内部核心保持一致。

**为什么**：把前后端运行时与工具链拉到当前最新版本，避免继续累积跨大版本的升级
成本；本次升级未改动任何业务代码。

**兼容性**：TypeScript 7（原生编译器）、Vite 8 / Rolldown、pypdf 7、torch 2.15
均未触发源码修改；路由仍按页面懒加载，共享依赖合并进主 chunk（约 300 KB gzip）。

**验证**：

```text
cd backend  && uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
cd frontend && npm run check && npm test && npm run build
```

后端 705 passed，前端 166 passed；两套门禁全通过。

## 输出方式改为「自动 / 生成内容 / 知识库原文」

**变更**：工作台「输出方式」两档改三档，`auto` 为默认。新增
`services/output_mode_service.py`（`OutputModeResolver`）与 `prompts/output_mode.md`；
`POST /api/tasks` 与 `/api/tasks/stream` 在建任务前判定，判定结果与依据写进
`profile.output_mode_requested / output_mode_reason / output_mode_source`；
`TaskProfileOut` 增加三个回显字段；任务详情「输出方式」一格并排显示结果与「自动判定」。

**原因**：用户说「把那份文档一字不改给我」时去找「知识库原文」，说「根据资料写综述」
时去找「生成内容」——档位本来就该由任务描述决定。两条路径在建任务前就分岔
（Graph vs 确定性读文件），所以「自动」只能是**提交时的一次判定**，不能是第四种执行路径。
`auto` 因此不落库：`OutputModeRequest`（请求，含 auto）与 `OutputMode`（存储，两值）分开，
不动数据表、不影响历史筛选，重跑沿用判定结果。

**判定放在守卫之后**：不检索、范围内无文档、未配置模型时直接判生成，不花调用；
模型失败或返回非法枚举回退生成（`source=fallback`），不阻断任务。

**表单档位不回写**：`task_started` / `task_completed` 带回实际路径（`mode` / `profile` /
`verbatim`），但不再 `setOutputMode`——否则第一次判成原文后档位被改成固定值，
下次运行就不再自动。结果区改按 `mode` 渲染流程条与说明；「最近任务」在自动档下不筛输出方式。

**验证**：后端新增 `tests/test_output_mode.py`（11 例：模型判定 / 四条守卫 / 失败回退 /
非法枚举 / 非自动原样返回 / 整链路 auto→原文并回显 profile）；前端新增「自动档跑成原文时
表单仍是自动」用例。后端 715 passed（`test_provider_probe.py` 有 1 例与本次无关的环境性
失败：探测未监听端口时返回「超时」而非「无法连接」，`git stash` 后同样失败）；
ruff / pyright 全绿；前端 167 passed，`npm run check` / `build` 通过。

## 账号资料可维护：改昵称 / 改登录名 / 上传头像

**变更**：新增 `/api/profile`（`PATCH` 改资料、`POST/DELETE avatar`、`GET avatar/{user_id}`）
与 `services/avatar_service.py`；`users` 表新增 `avatar` 列（存文件名，旧库由迁移补列）；
`MemberOut` 增加 `avatar`；设置页「账号与安全」拆成「个人资料」（可编辑）与
「账号信息」（只读，含可复制的 uid）；侧栏与成员表改展示头像。

**原因**：原来用户名标注「创建后不可修改」、昵称只读、头像只有首字母——账号信息
只能靠管理员改库。识别基准本来就是 `user_id`（任务 / 共享 / 分组 / 凭证全存 uid），
所以放开改名是安全的，缺的只是入口。

**规则**：改昵称 / 头像不校验口令；改登录名必须带当前密码（入口凭证不能被静默改掉）；
头像只收 PNG / JPEG（按魔数判，不看扩展名），≤2MB，存文件、库里只留文件名。

**验证**：新增 `tests/test_profile_api.py`（10 例：改昵称免密、改登录名要密码、
重名 409、PNG/JPEG 通过、伪装 png 的文本 415、超 2MB 413、换头像删旧文件、
删头像后读取 404、未登录 401）；`conftest` 增加 `AVATARS_DIR` 隔离，避免测试写进
`data/avatars/`。后端 725 passed（`test_provider_probe` 那 1 例环境性失败仍在）；
ruff / pyright 全绿；前端 167 passed，`check` / `build` 通过。真实浏览器验证：
上传 1×1 PNG 后侧栏与资料卡都渲染出 blob 图，随后已删除，未在演示数据里留痕。

## 历史任务支持多选与全选批量删除

**变更**：新增 `POST /api/tasks/delete`（body `{task_ids: [...]}`，上限 200），返回
`deleted` / `running` / `missing` 三类 id；`TaskRepository.delete_tasks` 硬删
`tasks` 行（`task_runs` 走 `ON DELETE CASCADE`），并把 `memories.source_task_id`
置空；`CheckpointStore.delete_threads` 按 `thread_id` 清理 `checkpoints.db`。
历史页加复选框列、常驻批量操作条（已选 / 可删计数、全选、删除所选）与行内删除，
删除前弹二次确认（列出前 3 条任务名）。`TaskListValue` 暴露 `refreshTasks`，
删除后同步「最近任务」与顶栏胶囊。

**原因**：运行中的任务被删会让执行线程的后续写入落空（`tasks` 已删、`task_runs`
无主），因此一律跳过并提示先取消。表头复选框保持 AntD 原生「本页」语义，跨页
全选交给工具栏那颗标了条数的按钮——实测 `rc-table` 点表头时先调 `onSelectAll`
再调 `onChange`，自定义的「全选全部」会被随后的本页选中覆盖（只选中 9 条，可删
20 条）。表格原用 `scroll={{x:'max-content'}}`，最长任务名把表撑到 1283px，1440 下
操作列被推出可视区；改为固定最小宽 1040、操作列 152。

**骨架**：历史页骨架此前画了真实卡片并不存在的 56px 卡头，又漏画分页块（16+34+16），
两个误差互相抵消，卡片底边只差 2px 却内部错位 67px。本轮去掉卡头、补上操作条
（28+12）与分页块，逐块实测：卡片顶 0px、操作条 / 表格 / 末行各 1px、卡片底 2px。

**验证**：新增 `tests/test_task_delete.py` 8 例（级联删运行记录、记忆来源置空、运行中
跳过、他人任务归 missing、重复 id 去重、检查点按线程清、接口三类回显、空 / 超 200
返回 422、无检查点存储仍可删）；新增 `utils/taskSelection.test.ts` 7 例。后端 734
passed（2 个 smoke 用例默认不跑），ruff / pyright 全绿；前端 174 passed，
`check` / `build` 通过。真实浏览器（1440，22 条任务）：表头全选选 9 条（当页
减运行中）、工具栏全选 20 条、勾选不触发打开详情、删除 4 条后「可删」从 20 变 16、
提示「已删除 4 条任务记录」、运行中行复选框与行内删除均 disabled、无 JS 报错；
演示用任务已按 id 清理干净。

## 登录页加「记住密码 / 自动登录」，设置页可注销账号

**变更**：登录表单增加两个复选框与随状态改写的说明行；已保存的账号以标签列出，
点标签回填账号与密码，点 × 移除本机记录。`services/auth.ts` 把令牌存储拆成
「自动登录 → localStorage / 仅本次会话 → sessionStorage」，新增
`getAutoLogin` / `setAutoLogin` / `listSavedAccounts` / `rememberAccount` /
`forgetAccount` / `deleteAccount`（新键 `kb-agent.auth.accounts`、
`kb-agent.auth.auto_login`）。设置页「账号与安全」增加自动登录开关，并新增
「注销账号」卡片与确认弹窗（输入当前密码）。后端新增
`DELETE /api/auth/account`：`UserRepository.purge` 单事务删除个人数据并把
知识库 / 资料集 / 分组的所有权转给最早的管理员，`AccountService` 负责口令校验、
唯一管理员守卫、头像文件与检查点清理。

**原因**：令牌原先只存 localStorage，等于「自动登录」一直开着且无法关闭；关闭它
最直接的做法就是换存储位置，而不是另造一套会话语义。注销必须再输一次密码——令牌
被盗时损失应止于「能操作」，不该是「账号没了」。唯一的可用管理员注销会抽掉系统
的治理入口，因此拒绝；名下资产转交而不是删除，避免误删团队正在用的知识库。记住
密码按用户要求实现为明文存本机，并在提示行与文档中写明这不是安全机制。

**验证**：新增 `tests/test_account_delete.py` 4 例（清理个人数据 + 资产转交 + 头像
删除 + 登录态失效、密码错误拒绝、唯一管理员 409、有第二管理员时可注销），后端
738 passed，ruff / pyright 全绿；新增 `services/auth.test.ts` 9 例（账号去重与密码
清除、5 条上限、令牌按开关搬运、退出保留账号），前端 183 passed，`check` / `build`
通过。真实浏览器：登录页两开关与说明行、勾记住密码后退出可见账号标签且密码回填
10 位、点标签回填、点 × 后本地记录清空、关自动登录后令牌只在 sessionStorage、
设置页开关状态与令牌存储一致、错误密码注销被拒且弹窗保留、正确密码注销后回到
登录页且该账号重新登录返回 401、全程无 JS 报错。

## 修复：工作台「自动」输出方式下预设任务整块消失

**变更**：`utils/presets.ts` 的 `filterPresetsByMode` 对 `'auto'` 直接返回全部预设；
工作台在自动档下给 `verbatim` 预设的卡片加一条「点开会切到『原文输出』」说明。
新增测试用例「自动不锁输出方式：两种预设都保留，顺序不变」。

**原因**：加「自动」档时只改了历史页与最近任务，没有同步预设过滤。`'auto'`
不等于任何一条预设的 `output_mode`（只有 generate / verbatim），筛完就是空数组，
工作台的预设区于是整块变空。自动的语义是「提交时再判定」，预设本身仍带输出方式，
因此两种都该显示；点原文预设时表单按预设声明切到「知识库原文」，避免在自动档里
点一张原文卡片却被判定成生成内容。

**验证**：前端 184 passed，`check` / `build` 通过。真实浏览器（1440）：自动档
6 张卡片（5 条生成 + 1 条原文，第 7 条在「更多」里）、原文卡片带提示标签；生成内容
档 5 张、知识库原文档 2 张；在自动档点「输出知识库原文」后表单切到「知识库原文」；
无 JS 报错。

## 修复：成员 uid 收敛为「字母 + 数字」

**变更**：`new_user_id()` 改为 `u` + 12 位十六进制（无连字符），新增
`USER_ID_PATTERN` / `is_valid_user_id()` 作为唯一形状校验；`DEFAULT_USER_ID`
降级为「锚点」（默认留空，新库不再沿用其字面量）；`SqliteDatabase.normalize_user_ids()`
在认证 bootstrap 之后把旧库的 `u-<hex>` 与 `local-user` 就地改名，并同步 17 个
引用列（单事务、幂等、派生确定）；服务层兜底身份改用 `UNATTRIBUTED_USER_ID`
（`usystem000000`）；`/api/tasks` 等接口的 uid 校验统一走 `is_valid_user_id()`。

**原因**：uid 会出现在接口 URL、日志、头像文件名与运维脚本里，`local-user` 与
`u-3f9a…` 这类值在复制粘贴、双击选中、shell 里都容易被拆开或吞掉，抄错一次就是
「查不到这个人」。迁移只处理**确认过的旧格式**（`u-<hex>` / `local-user`），
不按「形状不合规就改」去扫——排障用的 `X-User-Id: bob` 一旦被改名，下次请求就
对不上账。顺序上必须先 bootstrap 再改名：反过来 bootstrap 找不到旧默认用户，
会另建管理员，历史数据留在没人能登录的账号下。

**验证**：新增 `tests/test_user_id_format.py` 19 例（形状校验、bootstrap 不沿用
旧字面量、17 个引用列全部跟随、`kb_shares` 非 user 主体不动、`u-<hex>` 只去连字符、
幂等、派生确定性、先 bootstrap 后改名保持历史归属、非遗留短 id 不改名、占位 uid
合规）；后端 757 passed（2 deselected），ruff / pyright 全绿；前端 184 passed，
`check` / `build` 通过。真实库 `data/sqlite/app.db` 已就地迁移：9 名成员改名
（`local-user` → `u3477cdab1575`，其余 8 个 `u-<hex>` 去连字符），5 条任务、
9 个登录令牌的归属都随迁，头像文件名同步为 `u3477cdab1575-74ec80f2.jpg`，
再跑一次规整返回空（幂等）。

## 功能：开放注册、找回密码增强与登录账号列表

**变更**：新增 `GET /api/auth/config` 与 `POST /api/auth/register`（默认开放，
`AUTH_ALLOW_REGISTRATION=false` 关闭；新账号固定 `member` / `active`，注册成功
直接签发令牌）；`AuthService.request_reset` 改为返回 `ResetRequestOutcome`，
同一账号发送验证码带 60 秒冷却（`AUTH_RESET_COOLDOWN_SECONDS`），邮件未配置 /
投递失败时删除刚写入的验证码并映射为 503 / 502；`reset/request` 响应新增
`retry_after` 并写明「未绑定邮箱请联系管理员重置」；管理员重置不存在的成员返回
404。前端登录页改为「登录 / 注册 / 找回密码」三段式，已保存账号改为可用
`↑↓` + `Enter` 选择的 `AccountPicker` 下拉列表（聚焦展示全部、输入过滤、× 只删
本机记录），找回密码增加冷却倒计时、未配置 SMTP 提示、内联一致性校验与重置后清除
本机旧密码。`AUTH_ALLOW_REGISTRATION` 与冷却项写入 `.env.example`。

**原因**：团队版此前只能由管理员在成员页手动加人，新成员无法自助进入；找回密码
在未绑定邮箱或 SMTP 未配置时只有含糊提示，且发送失败会留下验证码、前端也没有
重发冷却；登录页的已保存账号只是标签云，多个账号之间不能用键盘快速切换。
注册采用「开放 + 配置开关」而不是审批流，是为了在不增表 / 不改状态机的前提下
满足演示与部署两种场景；账号列表按最近登录排序并用键盘选择，减少重复输入。

**验证**：新增 `tests/test_auth_registration_reset.py`（注册创建 member 并自动登录、
重名 / 重复邮箱 409、弱密码 / 非法邮箱 / 空格 400、关闭开关 403、无邮箱注册、
认证开关、未知 / 无邮箱账号通用提示、验证码发送与冷却与改密、发送失败清码与错误
映射、管理员重置不存在成员 404）；后端 `pytest` 767 passed（2 deselected），
`ruff format --check` / `ruff check` / `pyright` 全绿。前端新增
`utils/loginAccounts.test.ts` 与 `services/auth.test.ts` 注册 / 配置 / 清旧密码用例，
`npm test` 191 passed，`npm run check` / `npm run build` 通过。真实库已把
`cmixed`（`admin-cmixed`）密码重置为 `admin12345` 并吊销其旧登录令牌。

## 修复：板块顶部标签栏在窄档下换行、不再均分

**变更**：删掉 `frontend/src/index.css` 中 `@media (max-width: 1200px)` 对
`.tabbar` 的覆盖（`flex-wrap: wrap`、`.tabbar__item { flex: 0 0 auto }`、
`.tabbar__extra` 整行下移），标签均分与右端贴右在所有宽度生效；
`.tabbar__extra` 注释改为「始终与标签同行」。

**原因**：1200 以下标签退回 92px 最小宽后缩到左侧一小撮、右边空半行；带 extra
的页面（知识库计数、技能 L1–L3、预设状态筛选）被推到第二行，与 `PageSkeleton`
按均分绘制的标签栏不再同构。用户截图定位到的就是 1080 档下同一块标签栏。

**验证**：无头 Edge 用真实 `index.css` 量测 760/900/1000/1100/1280 五档：
修复前知识库组 3 标签均只有 92px、标签栏容器高 85（两行），任务历史 5 标签
同样只剩 92px；修复后标签随宽度等分（167→340），容器恒为 44 高，`extra` 与
标签同行。前端 check / test（191 passed）/ build 通过。

## 新增：账号安全里绑定 / 修改邮箱，登录页支持邮箱验证码登录

**变更**：

- 数据表：`password_reset_codes` 换为 `auth_email_codes`（主键
  `(user_id, purpose)`，新增 `target` 列）；旧表在启动迁移时弃用（验证码 10 分钟过期）。
- 后端 `AuthService`：新增 `request_email_login` / `confirm_email_login` /
  `request_bind_email` / `confirm_bind_email`；找回密码、验证码登录、绑定邮箱共用
  「发码 + 冷却 + 校验」内部流程，但各用途独立存码、各自冷却、摘要绑定用途。
  摘要与验证码生成改名 `email_code_digest(user_id, purpose, code)` / `new_email_code()`。
- 后端接口：`POST /api/auth/email-login/request`、`POST /api/auth/email-login/confirm`、
  `POST /api/auth/email/request`、`POST /api/auth/email/confirm`；
  `/api/auth/config` 新增 `email_code_enabled`。
- 邮件服务：`send_reset_code` 抽出公共 `_send_code_email`，新增 `send_login_code`
  与 `send_bind_email_code`（验证码发往新邮箱）。
- 管理员改成员邮箱也会校验格式与占用（`update_member`）。
- 前端：登录页新增「验证码登录」分段；设置 → 账号与安全 → 邮箱行可绑定 / 修改
  （`EmailBindModal`：当前密码 + 新邮箱 + 验证码）；服务层新增
  `requestEmailLogin` / `loginWithEmailCode` / `requestBindEmail` / `confirmBindEmail`。

**原因**：邮箱此前只用于找回密码且只能由管理员维护。让它承担验证码登录与自助换绑时，
三条流程共用一张一账号一条的验证码表会互相顶掉，也无法阻止「找回密码的码拿去登录」；
改为按用途分键后各自独立。绑定 / 换绑属于凭据变更，需验证当前密码并向新邮箱发码，
确认时要求邮箱与发码时一致，且先验码再查占用（防止枚举已注册邮箱）；登录发码对
未绑定 / 停用邮箱统一返回通用提示。前端在 SMTP 未配置时不展示验证码登录入口，
并禁用绑定弹窗的发送与提交。

**验证**：新增 `tests/test_email_bind_login.py` 14 例（验证码登录发码 / 登录 / 一次性 /
冷却；未知或停用账号不发送且统一提示；错 5 次作废；过期；三用途互不通用；绑定需当前
密码、拒绝同邮箱与已占用邮箱、发往新邮箱并记录 target；确认时邮箱不匹配拒绝；
成功后新旧邮箱登录归属切换；无邮箱账号可绑定；确认前被抢先占用返回 409；
发送失败清码；管理员改邮箱去重；API 层错误映射）；后端 781 passed（2 deselected），
ruff / pyright 全绿。前端新增 4 例服务测试（195 passed），`check` / `build` 通过；
无头浏览器截图确认登录页四段切换不拥挤。

## 登录页收拢为「登录 / 注册」两个板块，设置新增单人模式

**变更**：

- 登录页：顶部分段只保留「登录 / 注册」（注册仍受 `registration_enabled` 控制）；
  「验证码登录」与「忘记密码？」改为登录板块内的交替链接，进入子视图后带标题说明与
  返回入口；SMTP 未配置时隐藏验证码登录链接并自动退回密码登录；注册页移除底部
  「已有账号？去登录」冗余链接（顶部分段已覆盖）。
- 单人模式：`SoloModeProvider` / `useSoloMode`（`state/soloMode.tsx`，持久化到
  `localStorage` 的 `self-agent.solo-mode`，默认关闭）；设置 → 界面 → 使用模式新增
  「单人模式」开关，「重置全部设置」会一并关闭它。
- 单一页面显隐判据：`state/nav.tsx` 新增 `SOLO_HIDDEN_PAGES` 与
  `isPageVisible(key, isAdmin, soloMode)`，供侧栏、顶栏切换器、全局搜索、快捷键共用。
- 开启后的界面收口：隐藏「团队管理」「接入与自动化」页面入口与快捷键；知识库页只留
  「文件」标签，隐藏共享关系图、资料集、共享 / 共享情况按钮、对外共享统计与待审批
  提示，并跳过分组 / 关系图 / 成员请求；停掉团队待办徽标轮询与团队页 chunk 预取；
  若正停在被隐藏页面自动回工作台，已挂载的隐藏页从渲染集合剔除。后端接口与数据不变。
- 样式：`.login-card` 内边距加大，新增 `.login-subhead`（子视图标题说明）与
  `.login-links--split`（底部交替链接左右分布）。

**原因**：登录页此前把「登录 / 验证码登录 / 注册 / 找回密码」四段并列在顶部，低频入口
占掉了切换条；实际上用户心智只有「登录」和「注册」两个动作。单人使用场景下团队管理、
共享与接入入口仍全部露出，对个人使用者是噪音；用一个可随时开关的浏览器级偏好把入口
藏起来，既保持界面简洁，也不破坏原有团队数据与接口。

**验证**：前端 `npm run check`（格式 / lint / 类型）、`npm test`（新增 soloMode 3 例、
hotkeys 单人模式 1 例）、`npm run build` 全部通过；无头浏览器实测登录页两个板块、
验证码 / 找回子视图切换与设置页单人模式开关，并确认开启后侧栏、顶栏切换器、全局搜索、
知识库页与快捷键均不再出现团队入口，关闭后全部恢复。

## 邮箱验证码登录改为「预留邮箱线索 + 完整邮箱匹配」

**变更**：

- 登录页验证码子视图顶部新增预留邮箱线索块（`.login-reserved`，使用 `--ws-*` 材质
  token）：显示本机最近登录账号的预留邮箱脱敏地址（如 `a***e@example.com`）与说明；
  邮箱框标签改为「完整邮箱」、固定为空，必须由用户输入完整地址。
- 线索只来自本机已保存账号：`SavedAccount` 新增 `email`（登录 / 注册 / 验证码登录成功
  时随 `user.email` 写入，成员信息带回来了就以最新为准），`utils/loginAccounts.ts`
  新增 `reservedEmailOf` 取最近登录的预留邮箱（账号本身就是邮箱的旧记录也能兜底）；
  不新增公开接口回显账号邮箱。
- 发码语义：`POST /api/auth/email-login/request` 只有与预留邮箱完全一致（忽略大小写）
  才发码；不一致 / 未绑定 / 停用统一返回 `sent=false`、`email_hint=null`、文案
  「邮箱与预留邮箱不一致，验证码未发送」，不进入冷却。前端按 `sent` 区分「已发送」
  与「未发送」——此前无论是否发出都会把按钮切成「重新发送」并起 60 秒冷却。
- 统一邮箱脱敏规则：后端 `auth/service.py` 删除重复的 `_mask_email`，改用
  `email_service.mask_email`；与前端 `maskEmail` 同一套「前后各留几位、中间打码、
  域名保留」规则（本地部分 ≤2 位留首字符，3–5 位留首尾各 1 位，≥6 位留前 2 与末 2 位：
  `alice@example.com` → `a***e@example.com`、`reader@example.com` → `re***er@example.com`）。

**原因**：此前验证码登录只有一个空白邮箱框，用户不知道验证码会发往哪个已预留邮箱，
猜错时也提示「如果该邮箱已绑定账号，验证码已发送」，既不明确也无从核对。改为像微软
登录那样先露出预留邮箱的前后几位，再让用户补全完整邮箱，一致才发码：既给出可核对的
线索，也不把完整预留邮箱或账号邮箱列表暴露给未登录访客。

**验证**：后端 `ruff format --check` / `ruff check` / `pyright` 全绿，`pytest` 781 passed
（更新 `test_email.py`、`test_email_bind_login.py`、`test_auth_registration_reset.py`
的掩码与提示断言）；前端 `npm run check` / `npm run build` 通过，`npm test` 201 passed
（新增 `reservedEmailOf` 与 `rememberAccount` 记邮箱的用例，更新 `maskEmail` 断言）。
无头 Edge 实测：线索块显示 `a***e@example.com`、邮箱框为空、卡片 420×630 无横向溢出；
输错邮箱回 `sent=false` 后提示「邮箱与预留邮箱不一致，验证码未发送」、按钮保持
「发送验证码」且不进冷却；改成预留邮箱后提示「验证码已发送至 a***e@example.com」并
进入 60 秒倒计时；无 JS 异常。

## 验证码登录的预留邮箱线索改由服务端提供（公开提示接口）

**变更**：

- 新增公开接口 `GET /api/auth/email-login/hint → {hints: ["a***e@example.com", ...]}`：
  返回已绑定且可用账号的邮箱掩码（前后几位 + `*` + 域名，去重、按创建顺序），
  **不含完整地址**。`AuthService.reserved_email_hints()` 只取 `status=active` 且
  有邮箱的账号，停用 / 未绑定账号不出现。
- 登录页验证码子视图改为拉取该接口并列出预留邮箱掩码（`.login-reserved__masks`，
  多个地址自动换行）；本机已保存账号的 `SavedAccount.email` 仅在服务端无返回时
  作为兜底（`resolveReservedHints`）。输入完整邮箱与预留邮箱匹配一致才发码的语义不变。
- 样式：`.login-reserved` 改为「标签 + 掩码列表 + 说明」三段，新增
  `.login-reserved__masks`（flex 换行），其余沿用 `--ws-*` / `--ant-*` 变量。

**原因**：上一版线索只从浏览器 `localStorage` 的已保存账号来，换设备或清缓存后
登录页没有任何提示，用户仍不知道要输入哪个邮箱。把线索放到服务端，任何设备打开
登录页都能看到预留邮箱的前后几位；代价是未登录访客能看到脱敏后的预留邮箱列表，
完整邮箱与登录能力仍不泄露。

**验证**：后端 `ruff format --check` / `ruff check` / `pyright` 全绿，`pytest` 782 passed
（新增 `reserved_email_hints` 过滤停用 / 未绑定与掩码断言，以及 `/email-login/hint`
接口用例）；前端 `npm run check` / `npm run build` 通过，`npm test` 203 passed（新增
`fetchEmailLoginHints` 与 `resolveReservedHints` 用例）。无头 Edge 模拟全新浏览器
（`localStorage` 为空）实测：线索块显示服务端返回的 `a***e@example.com` 与
`ch***an@example.com`，卡片 420×657 无横向溢出；输错邮箱提示「邮箱与预留邮箱不一致，
验证码未发送」且不进冷却；输对后提示「验证码已发送至 a***e@example.com」并进入
60 秒倒计时；无 JS 异常。

## 验证码登录改为按用户名提示该账号的预留邮箱

**变更**：

- `POST /api/auth/email-login/hint {account} → {email_hint}`（公开）：按用户名或邮箱
  查该账号的预留邮箱掩码，`AuthService.reserved_email_hint` 只认已绑定且可用的账号；
  账号不存在 / 停用 / 未绑定邮箱统一返回 `null`（不区分原因，不含完整地址）。此前的
  `GET /api/auth/email-login/hint`（列出全站所有预留邮箱）删除。
- `POST /api/auth/email-login/request` 支持可选 `account`：带上时按该账号的预留邮箱
  比对完整邮箱，指向别的账号的邮箱也不发码；不带时保持旧行为。
- 登录页验证码子视图改为「用户名 → 预留邮箱线索 → 完整邮箱 → 验证码」：用户名用
  `AccountPicker`（输入停顿 250ms 再查接口）；密码登录里填的用户名切到验证码登录时
  保留并立即查线索，在验证码视图改了用户名切回密码登录 / 忘记密码也带回去；换账号
  会重置上一账号的发送状态。账号未绑定预留邮箱时显示警告「该账号未绑定预留邮箱」并
  禁用完整邮箱、发送与登录按钮，提示返回密码登录或找管理员绑定。
- 前端 `fetchEmailLoginHint(account)` 取代 `fetchEmailLoginHints()`；
  `utils/loginAccounts.ts` 以 `localReservedHint(accounts, account)` 取代
  `reservedEmailOf` / `resolveReservedHints`，仅在服务端请求失败时兜底。

**原因**：上一版把全站所有预留邮箱的掩码都列出来，既暴露了账号数量/邮箱线索，也不符合
「输入用户名后再提示该账号预留邮箱」的交互（忘记密码时用户名已经在输入框里，保留即可）。

**验证**：后端 `ruff check` / `pyright` 全绿，相关测试 58 passed（新增按用户名查掩码、
停用 / 未绑定 / 不存在返回 null、账号与邮箱不匹配不发码、接口断言）；前端 `npm run check`
通过，`npm test` 203 passed（更新 `fetchEmailLoginHint`、`requestEmailLogin` 带账号、
`localReservedHint` 用例）。无头 Edge 实测：密码登录填 `alice` → 点验证码登录后用户名
保留并显示 `a***e@example.com`；完整邮箱填错提示「邮箱与预留邮箱不一致，验证码未发送」
且不进冷却；填 `Alice@Example.com` 后提示已发送并进入 60 秒倒计时；改成 `bob` 显示
「该账号未绑定预留邮箱」并禁用邮箱输入、发送与登录；切回密码登录用户名带回；无 JS 异常
与控制台报错。

## 修复「上次任务」重新执行报 409

**变更**：`POST /api/tasks/{id}/rerun` 按结果 `scope` 里保存的用户原始选择
（`category_ids` / `selected_document_ids`）还原检索请求再走 `_resolve_retrieval`：
按「全部知识库」执行的任务结果会被冻结成 `retrieval_mode=selected` + 空原始选择，
此前会被当成「指定范围但没选东西」直接 409；现在原始选择为空时按 `all` 重新解析
（同样冻结为当前成员可见的文档），`none` 保持不检索，真正的 `selected` 仍按原范围
重新解析。

**原因**：`_resolve_retrieval` 把 `all` 解析成 `selected` + 冻结的 `document_ids`，
但 `scope` 里只保留用户原始选择（`all` 时为空）；重跑只看 `retrieval_mode` 就按
`selected` 再解析，必空必 409。

**验证**：新增回归测试 `test_rerun_accepts_task_run_over_whole_knowledge_base`（复现
冻结成 selected 的历史结果，重跑返回 200 并完成）；`tests/test_task_resume.py`、
`tests/test_verbatim.py` 共 32 passed。

## 2026-12-23

### 前端多端准备重构

**变更**：

- 新增 `frontend/src/client/`，把与平台无关的协议逻辑从 React / 浏览器代码中拆出：
  - `config.ts`：API 前缀可配置（Web 默认 `/api`），提供 `configureApiBase` /
    `apiUrl`，Auth 与 API service 不再各自重复 `const API_BASE`；
  - `sse.ts`：增量 SSE 解析器 `SseParser`，支持跨 chunk、CRLF / CR、多行 `data:`、
    注释行与 `event:` 字段；`services/api.ts` 的流式读取改用它；
  - `storage.ts`：`KeyValueStorage` / `ClientStorage` 接口与 Web 实现
    （localStorage / sessionStorage + 内存兜底），`services/auth.ts` 的令牌、
    用户缓存、已保存账号改走适配层。
- 新增 `src/client/config.test.ts`、`sse.test.ts`、`storage.test.ts`（共 11 个用例）。
- 未改 UI、API 协议、AgentState、LangGraph 拓扑或 SQLite 结构。

**原因**：后端是纯 HTTP / SSE，未来可能接入 Flutter 或其它客户端；先把 API 地址、
SSE 线格式与本地存储语义集中到无 React 依赖的模块，避免协议知识散落在页面和
浏览器 API 里。这也是 Flutter 评估中「能复用契约、不能复用 UI 代码」的落地边界。

**验证**：`cd frontend && npm run check`、`npm test`（214 passed，较基线 +11）、
`npm run build` 通过。

### Flutter 统一 Web / Android / Windows 可行性评估

**变更**：

- 新增 [`docs/client-contract.md`](./client-contract.md)：鉴权、任务 SSE 事件与状态机、
  断线重连、错误体、导入导出、本地状态归属、Web 到原生端的平台映射与契约变更规则。
- 新增 [`docs/flutter-feasibility.md`](./flutter-feasibility.md)：平台能力矩阵、
  Flutter Web 的具体限制、2–4 天 PoC 清单、方案对比与粗略工作量。
- 同步更新 `AGENTS.md`（§0 单一来源、§17 多端边界、§22 前端测试）、
  `docs/standards.md`（单一来源 / 前端标准 / 同步矩阵 / 检查清单）、
  `docs/architecture.md` §4.15、`README.md` 文档入口与目录说明。

**结论摘要**：技术上可行、后端与任务编排无需重写，但现有约 2.8 万行 TS / TSX
无法复用，属于重写而非重构；Android / Windows 风险较低，Flutter Web 是短板
（HTML renderer 已移除、CanvasKit / Skwasm 首屏与 WebGL 要求、SSE 需 fetch 流式
适配器、`flutter_markdown` 已停止维护）。建议保留 React Web、Flutter 先覆盖
Android / Windows；若必须一套代码覆盖三端，先按评估文档 §4 做 PoC 再决定。

**验证**：文档改动不影响运行代码；与前端重构共用同一轮 `npm run check` /
`npm test` / `npm run build`。当前环境未安装 Flutter SDK，未做 PoC，评估中的平台
结论需在动手前复验。

### AI 主导重写的工作量与费用评估

**变更**：在 [`docs/flutter-feasibility.md`](./flutter-feasibility.md) §6.1 补充
「如果由 AI 主导重写」的估算：PoC 约 1–3 人天人工、核心端约 2–3 人周人工、
全功能三端对齐约 4–8 人周人工（1 人 + AI 的墙钟约 4–8 周）；同时给出
DeepSeek Flash / V4 Pro、Claude API / 订阅四类纯 token 费用估算，并引用
2026-12 公开价目与一个百万行迁移案例作为参照。

**原因**：人工估算（18–30 人周）回答不了「让 AI 直接重写要多少」。
把 AI 主导时的人工投入、墙钟时间、token 费用与主要验收瓶颈分开写清楚，
避免把 AI 当成零人工成本的一次性交付。

**结论**：token 费用通常只是人力成本的零头（DeepSeek Flash 约几十到几百元，
选 Claude 等约几百到几千元）；真正占大头的是真机 / 跨平台验收与迭代。
**验证**：仅文档调整，未改代码，未重跑前端门禁；费用为公开牌价估算，
以动手时官方价目为准。

### 手机端精简版落地（Flutter / Android）

**变更**：

- 新增独立 Flutter 工程 `mobile/`（Flutter 3.50.4 / Dart 3.14.4，Android 优先），
  按评估文档方案 A 只做精简伴侣 App，不重写 Web。
- 已实现：登录 / 注册（注册开关与密码最小长度读 `/api/auth/config`）、
  任务提交（深度、输出方式、是否检索）、`POST /api/tasks/stream` SSE 进度、
  `writer_token` 章节草稿、阶段状态、终止 / 继续 / 重新生成、结果 Markdown /
  来源 / 校验 / 失败章节 / 用量、任务历史与详情、退出登录。
- 架构：`lib/core/`（ApiClient、SseParser、DTO、地址规范化）、
  `lib/state/`（SessionController、TaskRunState + TaskRunner、HistoryController）、
  `lib/screens/`（登录、首页 / 历史 / 我的、任务页）；令牌走
  `flutter_secure_storage`，普通偏好走 `shared_preferences`，不保存密码。
- 任务执行归属后端：切后台 / 断网只断本地订阅；回到前台且未结束时重新订阅
  `GET /api/tasks/{id}/stream`，终止必须显式调用 cancel。
- 新增 11 个 Dart 测试：SSE 增量解析、服务器地址规范化、任务事件归并 / 终态 /
  失败 / 续跑 / 历史详情。
- 手机端已接入 Quality workflow（`mobile/**` 触发，`flutter analyze` +
  `flutter test`）；APK 构建仍在本地执行。
- 本机工具链（Flutter / JDK 21 / Android SDK）装在仓库根 `.tools/` 并加入
  `.gitignore`；Gradle wrapper 改用腾讯云镜像（GitHub 在部分网络不可达）。
- `.dockerignore` 排除 `.tools/` 与 `mobile/`，避免本地工具链进入 Web / 后端镜像构建上下文。
- 同步文档：`mobile/README.md`、`AGENTS.md`、`docs/standards.md`、
  `docs/architecture.md` §4.15、`docs/client-contract.md`、
  `docs/flutter-feasibility.md`、`docs/design.md` §17、根 `README.md`、
  `.github/workflows/quality.yml`。

**原因**：Web 端已足够完整，先用 Flutter 做 Android 精简版验证任务闭环与移动端
体验；后端与 `docs/client-contract.md` 原样复用，避免为了手机端改协议或重写 Web。

**验证**：

```text
cd mobile
flutter analyze          0 issues
flutter test             11 passed
flutter build apk --debug   成功（app-debug.apk 约 190MB）
flutter build apk --release 成功（app-release.apk 约 54MB，模板使用 debug 签名）
```

当前环境是无 Android 设备的 WSL，`adb devices` 为空；SSE 真机刷新、切后台重连、
APK 安装与视觉验收仍待在有设备的环境完成。后端未改，未运行后端门禁。

### 独立后端启动脚本 `run-backend.sh`

**变更**：

- 新增根目录 `run-backend.sh`：只启动 FastAPI 后端，默认监听 `0.0.0.0:8000`，
  供 Web 与 WSL + Windows Android 模拟器 / 真机共用；支持 `BACKEND_HOST` /
  `BACKEND_PORT` / `BACKEND_RELOAD` 环境变量与 `--help`。
- 脚本会 `unset VIRTUAL_ENV`（忽略旧终端里指向旧仓库的激活环境），并检查
  `backend/.venv/bin/uvicorn` 的 shebang；若仍指向失效路径则给出重建命令。
- 文档补充：根 `README.md`、`mobile/README.md` 说明不要与 `run.sh` 同时启动后端；
  Web 另开终端 `cd frontend && npm run dev`。`.dockerignore` 排除该脚本。

**原因**：`run.sh` 的后端只监听 `127.0.0.1` 且同时启动 Web，手机 / Android 模拟器
需要单独的后端入口；仓库从 `self_agent` 改名后，旧 `backend/.venv` 的脚本 shebang
与旧 `VIRTUAL_ENV` 会导致 `uv run` 报 `Failed to spawn: uvicorn`，需要给出可操作的
排查与修复命令。

**验证**：`bash -n run-backend.sh`、`./run-backend.sh --help` 通过；本机用
`BACKEND_PORT=8765 BACKEND_RELOAD=0 ./run-backend.sh` 启动，`GET /api/health`
返回 200，Embedding 预热完成。后端代码未改。

### 修复手机端历史任务结果区空白

**变更**：

- 新增 `mobile/lib/widgets/markdown_view.dart` 的 `AppMarkdown`：结果 Markdown
  改用它渲染。它在旧 Material Theme 中显式补齐标题 / 正文 / 小字号，并始终传入
  `MarkdownStyleSheet.fromTheme`，任务页不再自己构造旧 Theme。
- 新增 `mobile/test/markdown_view_test.dart`（浅色 / 深色两套主题各渲染一次），
  捕获 `MarkdownStyleSheet.fromTheme` 的断言回归。
- `mobile/README.md` 测试数更新为 12。

**原因**：`flutter_markdown_plus` 依赖旧 `ThemeData.textTheme` 的字号；Flutter 3.50
的旧 `ThemeData` 默认 `bodyMedium.fontSize` 为 null，`MarkdownStyleSheet.fromTheme`
触发断言。结果区在 debug 包显示错误占位，在 release 包表现为标题下的大块空白
灰色区域。补齐字号后正文、标题、引用块和引用来源正常显示。

**验证**：`cd mobile && flutter analyze` 0 issues、`flutter test` 12 passed；
重新构建并安装 release APK 到 `emulator-5554`，从任务历史打开
`f9abeea2-cc32-47e1-a6d6-eb298c3e7370`，标题、正文与校验引用块正常呈现。

### 手机端深色模式与技能 / 知识库只读界面

**变更**：

- 新增 `mobile/lib/state/theme_controller.dart`：外观三态（跟随系统 / 浅色 / 深色）
  存本机 `SharedPreferences`（`mobile.theme_mode`）；`TeamKbApp` 用其驱动
  `MaterialApp.themeMode`。`我的 → 外观` 提供分段选择。
- 底部导航扩为「任务 / 历史 / 知识库 / 技能 / 我的」；新增：
  - `KnowledgePage` / `KnowledgeDetailPage`：只读知识库列表、文档列表、分类与权限
    标签；无权限的知识库不可进入详情。
  - `SkillsPage` / `SkillDetailPage`：只读技能列表、指令正文、附件内容。
  - `KnowledgeController` / `SkillsController`、只读 API 方法，以及知识库 / 文档 /
    分类 / 技能 / 附件 DTO。
  - `ReadOnlyNotice`、`InfoChip`、`ErrorView`、`EmptyView`、`InlineError` 共享组件。
- 新增测试：主题读写、暗色 / 浅色主题下的只读页面导航与渲染；`flutter test`
  共 15 个通过。
- 同步更新根 `README.md`、`mobile/README.md`、`AGENTS.md`、`docs/architecture.md`、
  `docs/design.md`、`docs/standards.md`，把「手机端只做任务闭环」改为「任务闭环 +
  技能 / 知识库只读浏览」。

**原因**：手机端此前只跟随系统主题，无法在系统浅色时单独切换深色；知识库与技能
在 Web 端可用但手机端完全没有入口。先提供只读浏览满足查看需求，同时不引入上传、
编辑、共享等高风险写操作。

**验证**：`cd mobile && flutter analyze` 0 issues、`flutter test` 15 passed；
重新构建 release APK 并安装到 `emulator-5554`，验证深色切换、重启后保持深色、
知识库列表 / 详情（含分类与文档权限标签）、技能列表；技能详情的导航与指令正文由
widget 测试覆盖。真机体验与页面视觉验收仍待完成。

### 统一品牌图标与 Android 启动图标

**变更**：

- 新增 `branding/app-icon.svg`（完整图标）与 `branding/app-icon-mark.svg`（透明标记），
  以及 [`branding/README.md`](../branding/README.md) 的颜色 / 用法 / 重新生成说明。
  图标为青绿渐变圆角底 + 米白打开书本 + 薄荷四角星，代表知识库与智能助手。
- Web favicon 替换为同一图标的副本 `frontend/public/favicon.svg`。
- Android 图标全部替换：传统 `mipmap-*/ic_launcher.png`、Adaptive Icon
  `mipmap-anydpi-v26/ic_launcher.xml` + 前景 `ic_launcher_foreground.png` +
  渐变背景 `drawable/ic_launcher_background.xml`。
- 手机端启动页与登录页的通用星标替换为 `mobile/assets/brand/app-icon.png`，
  该 PNG 由 `branding/app-icon.svg` 渲染。
- 更新 `AGENTS.md` 的单一来源表、根 `README.md`、`docs/design.md`、
  `mobile/README.md`。
- 新增 `frontend/src/theme/brandAssets.test.ts`：断言 Web favicon 与
  `branding/app-icon.svg` 内容一致，避免后续只改一边。

**原因**：手机端原来使用 Flutter 默认图标，Web favicon 还是旧的蓝色文档图标，
与当前唯一青绿强调色不一致；需要一份语言无关的 SVG 源文件，同时给 Android 和
后续 Web 使用。

**验证**：SVG 已按 16 / 32 / 64 / 512 像素渲染检查；前端 `npm run check`、
`npm test`（215 passed）、`npm run build` 通过；手机端 `flutter analyze`
0 issues、`flutter test` 15 passed；重新构建 release APK 并安装到
`emulator-5554`，系统 App info 显示新的 Adaptive Icon，App 可正常启动。重新生成
PNG 的命令记录在 `branding/README.md`。
