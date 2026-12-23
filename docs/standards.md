# 工程与设计规范

本文件是项目的**长期规范**：写代码、改界面、补文档、提交与交付时都以此为准。
它只描述「当前应该怎么做」，不记录某次改动的来龙去脉（那属于
[`changelog.md`](./changelog.md)）。

## 1. 优先级与适用范围

文档冲突时，按以下顺序取上限：

```text
AGENTS.md  >  docs/standards.md  >  docs/design.md  >  docs/changelog.md
```

- `AGENTS.md`：架构边界、Agent 行为、数据与安全红线，**不可被其它文档覆盖**。
- `docs/standards.md`（本文件）：工程、视觉、内容、文档与交付标准。
- `docs/design.md`：当前主题与交互的**实现决策**，解释「为什么是现在这样」。
- `docs/changelog.md`：只追加的历史记录，不作为规范依据。

新增规范先改本文件；只影响某一处实现的取舍写进 `design.md`；
一次改动的日期、原因与验证结果写进 `changelog.md`。

## 2. 技术栈与命令

| 层 | 技术 | 入口 |
| --- | --- | --- |
| 后端 | Python 3.14 · uv · FastAPI · LangGraph | `backend/` |
| 检索 | ChromaDB + 本地 Embedding | `backend/app/rag/` |
| 持久化 | SQLite（应用数据 + checkpoint） | `backend/app/memory/` |
| 前端 | React 19 · TypeScript · Vite+ · Ant Design | `frontend/` |
| 手机端 | Flutter 3.50 · Dart 3.14（Android 优先，精简伴侣） | `mobile/` |

固定命令（提交前必须能原样跑通）：

```bash
# 后端
cd backend
uv run ruff format --check .
uv run ruff check .
uv run pyright
uv run pytest -q

# 前端
cd frontend
npm run check        # 格式 + lint + 类型（vp check）
npm test             # Vitest：纯逻辑与状态模块
npm run build        # tsc --noEmit + vp build

# 手机端（Flutter）
cd mobile
flutter analyze
flutter test
```

需要自动修复格式时用 `npm run check:fix`；**不要**用删除测试的方式绕过失败。

## 3. 单一来源

同一类信息只允许有一个权威来源，其它位置只能引用或生成。

| 信息 | 唯一来源 | 消费方式 |
| --- | --- | --- |
| 后端配置 / 密钥 | `backend/.env`（样例 `backend/.env.example`） | `app/core/config.py` 读取 |
| Agent 状态 | `backend/app/models/state.py` | 节点返回增量更新 |
| LLM Provider | `backend/app/llm/` + `llm_providers` 表 | 工厂按配置构造 |
| 前端色板 | `frontend/src/theme/config.ts` | AntD token + `--ws-*` 角色 |
| 材质角色 | `frontend/src/theme/cssVars.ts` | `main.tsx` 首次渲染前写入 `:root` |
| 布局尺度 | `frontend/src/theme/config.ts` 的 `LAYOUT` 与 `index.css` 的 `--ws-space-*` | 组件只读变量 |
| 导航与搜索分层 | `AGENTS.md` §17 + `docs/architecture.md` §4.13 | 页面按层实现 |
| 技能内容 | `data/skills/<id>/SKILL.md` | `app/skills/store.py` |
| 提交信息 | 本文件 §7 | 人工与 CI 共同遵守 |
| 客户端协议（鉴权 / SSE / 错误 / 本地状态） | `docs/client-contract.md` | Web 与其它客户端共同遵守 |
| 客户端运行配置 / SSE 解析 / 存储适配 | `frontend/src/client/` | `services/` 接线，页面只经 `services/` |
| 手机端事件状态归并 | `mobile/lib/state/task_runner.dart` | 页面只消费 `TaskRunState` |

**禁止**：在页面里写死颜色 / 间距 / 圆角；在 Agent 节点里直接建外部 Client；
在前端直接拼技能文件路径；把同一份数据同时塞进偏好表与记忆表。

## 4. 代码标准

### 后端

- 小函数、明确类型、Pydantic Schema；节点只做编排，业务落在 `services/` 或
  `agents/` 的可测试函数里。
- 所有外部 I/O 使用 async；同步 CPU / IO（解析、切分、Chroma 查询）放进线程或
  `ChromaStore` 的异步接口，**不得阻塞事件循环**。
- 质量门禁由 CI Quality workflow 的后端、前端、手机端三个 job 共同执行；
  手机端只跑 `flutter analyze` / `flutter test`，APK 构建在需要时本地执行。
- 错误必须分类并映射为可理解的 API 错误；禁止把 traceback 返回给前端。
- 重试有上限（默认 2），耗尽后安全结束；不允许无限循环。
- 日志包含 `task_id` / `node` / `event` / `duration` / `status` / `error_type`，
  不打印 API Key、Authorization、完整 Prompt。
- 类型检查覆盖 `app/` 与 `tests/`，两边都保持 0 error；测试夹具使用真实 TypedDict。

### 前端

- 组件只消费 AntD 语义变量（`--ant-*`）与材质角色（`--ws-*`），不写裸色值。
- 新交互优先抽出纯函数 / 归并函数再测试；不为测试引入浏览器 E2E。
- 与平台无关的协议逻辑（API 前缀、SSE 解析、键值存储适配）放 `src/client/`，
  不引入 React / DOM；`services/` 做浏览器接线，页面不直接拼接口地址。
- 新客户端按 `docs/client-contract.md` 实现，不假设 localStorage / EventSource /
  DOM 在所有端可用；Flutter 精简版已落地 `mobile/`，继续扩展端（iOS / Windows /
  Web）前先按 `docs/flutter-feasibility.md` §4 复验。
- 页面按需加载（`React.lazy`），共享依赖留在应用壳。
- 颜色同时要满足深浅两套主题；新增 token 必须同时补 `dark` / `light`。
- 可点控件必须有可见的 hover 与 `:focus-visible`；图标按钮补 `aria-label`。
- 尊重 `prefers-reduced-motion`；玻璃材质在
  `prefers-reduced-transparency: reduce` 下回退为不透明面板。

### 测试

- 单元：Planner JSON 解析、State Schema、RAG 检索、Validator、SQLite 仓储、
  LLM Provider、记忆去重、预算与引用预检查。
- 集成：FastAPI → LangGraph → Mock LLM → RAG → 最终结果。
- 真实 API 只作为 `smoke` 标记的冒烟测试，默认跳过。
- 前端：`src/utils/*.test.ts` 与 `src/state/*.test.tsx`，Mock `services/api`。

### 手机端（Flutter）

- 手机端是**精简伴侣 App**，覆盖登录 / 任务 / 进度 / 结果 / 历史，以及技能与知识库的
  只读浏览；上传、编辑、共享、预设、团队与模型服务留在 Web，不把桌面交互塞进手机。
- 协议与事件语义以 `docs/client-contract.md` 为准；SSE 解析与任务事件归并放
  `mobile/lib/core/`、`mobile/lib/state/`，不混进页面，不展示隐藏推理。
- Android 本地演示才允许明文 HTTP；正式部署必须 HTTPS，令牌只进安全存储。
- 质量门禁：`cd mobile && flutter analyze && flutter test`。

## 5. 视觉标准

### 5.1 颜色三层

```text
色板（theme/config.ts）
  ↓
语义 / 角色（AntD --ant-* + 材质 --ws-*）
  ↓
组件（index.css 与页面样式）
```

- 组件层不直接读色板裸值。
- 只保留一套青绿强调色；状态色（成功 / 警告 / 错误 / 信息）只承担语义。
- 实心选中态 = 青绿渐变底 + 米白字；不用整圈彩色边框表达选中。

### 5.2 材质

- 侧栏 / 顶栏：半透明 chrome + 背景模糊，边界用「顶受光 + 一线接缝」。
- 卡片：半透明面板 + 顶部 1px 受光；只在可交互卡片 hover 时挂 `backdrop-filter`。
- 浮层（Dropdown / Select / Tooltip）保持不透明，避免压在卡片上串色。
- 弹窗 / 抽屉可以玻璃化，但必须同时提供 reduced-transparency 回退。

### 5.3 按钮与胶囊

- 形状由「体 + 顶部 1px 受光」给出，`border: 0`。
- hover 只加深体或提亮字，不做位移；主按钮可抬 1–2px。
- 输入框、焦点环、代码角标保留边框：它们是可编辑 / 可定位控件，不是装饰。
- 选中态才用实心渐变；未选中态用 `--ws-chip` 一档浅体。

### 5.4 布局与导航

- 导航分层固定：侧栏放一级页面；顶栏放页面身份与临时页内搜索；
  内容区顶部放 `PageTabs`；dock 放当前页操作 / 页内搜索 / 全局动作 / 任务胶囊。
- 同一个动作只出现一处，不在顶栏、侧栏、dock 重复。
- dock 是 16px 托盘 + 38px 浅键，不是 999px 胶囊；分隔线两端淡出。
- 断点：`1200px` 收起 dock 页面操作、`1080px` 侧栏退化为单列、
  `900px` 隐藏顶栏说明、`768px` 收窄搜索。

### 5.5 字体

- 正文使用系统无衬线；数字、ID、键帽、计数、代码统一 `--ws-font-mono`。
- 正文行高 1.6，阅读区 1.75；Markdown 正文最大 76ch。

### 5.6 加载态与页面常驻

- **首帧先加载态**：数据页 `loading` 初始为 `true`；空态只在「已加载且确实为空」
  时出现，不允许先闪空态再变内容。
- **骨架与真实内容同高**：骨架槽位数量、行数要和加载完成后的结构一致；
  懒加载统一用 `PageSkeleton`（标题行 + 卡片），不用居中 spinner。
- **页面常驻**：访问过的页面保持挂载，切走只隐藏；切回不重建、不重新请求、
  不重置滚动与筛选。回到页面时用 `usePageActivated` 做一次静默刷新。
- **活跃态门控**：搜索注册、数字键 1–9、顶栏刷新、dock 页面操作只属于当前页
  （`PageActivity` / `usePageActive`）；隐藏页不得注册全局动作。
- **滚动位置分页保存**：内容区是唯一滚动容器，切页时保存上一页、恢复下一页。
- 交互的 hover / `:focus-visible` / `aria-label` 要求不变，见 §4。

## 6. 内容标准

- 文档、注释、提交信息统一使用中文；专有名词保留原文（LangGraph、ChromaDB、
  DeepSeek、Ant Design）。
- 不把模型隐藏推理写进用户可见内容；只展示结构化步骤与状态。
- 界面文案说「做什么 / 结果是什么」，不描述内部实现细节。
- 错误文案给可操作建议（检查密钥、启动本地服务、缩小检索范围）。

## 7. 提交规范

采用 Conventional Commits，格式：

```text
<type>(<scope>): <description>
```

- 类型：`feat` / `fix` / `refactor` / `perf` / `test` / `docs` / `style` /
  `chore` / `build` / `ci` / `revert`。
- 冒号后**恰好一个空格**；描述用祈使句、小写开头、不加句号。
- scope 可选，常用：`theme` / `frontend` / `backend` / `agent` / `rag` /
  `memory` / `docs`。
- 代码与文档分提交：先 `feat(...)`，再 `docs: ...`；不把两类改动混在一个提交里。

示例：

```text
feat(theme): 对齐 self-web 材质与强调色
ci(frontend): 接入 vp check 质量门禁
docs: 补齐工程规范、设计说明与变更记录
```

## 8. 文档地图与同步矩阵

| 改动类型 | 必须同步 |
| --- | --- |
| 新增 / 修改 Agent 节点或拓扑 | `AGENTS.md`、`docs/architecture.md` |
| 修改 API 协议 | `AGENTS.md` §18、`docs/api.md` |
| 修改数据表 / 迁移 | `AGENTS.md` §13、`docs/architecture.md` |
| 修改检索 / 预算 / 校验策略 | `AGENTS.md` §11–§16、`docs/architecture.md` |
| 修改主题 token 或视觉规则 | `docs/design.md`、`docs/changelog.md` |
| 新增页面或导航动作 | `AGENTS.md` §17、`docs/architecture.md` §4.13 |
| 修改客户端协议 / SSE / 存储边界 | `AGENTS.md` §17、`docs/client-contract.md`、`docs/architecture.md` §4.15、`docs/changelog.md` |
| 修改 API 协议 | `AGENTS.md` §18、`docs/api.md`（对外部分）、`docs/client-contract.md` |
| 引入 / 评估新的 UI 客户端 | `docs/flutter-feasibility.md`、`AGENTS.md` §17、`docs/architecture.md` §4.15 |
| 修改手机端 / 新增 Android 页面 | `AGENTS.md` §17、`docs/client-contract.md`、`mobile/README.md`、`docs/changelog.md` |
| 修改测试 / CI 门禁 | `docs/standards.md` §2、`AGENTS.md` §22 |
| 任何用户可见的改动 | `docs/changelog.md` |

README 只保留「当前规则速查表」与文档入口，不重复长篇规范。

## 9. 交付流程

```text
理解任务
  ↓
确认是否触及「Ask First」项（State / 拓扑 / 默认模型 / 数据表 / API / 删测试）
  ↓
实现（小步、可回滚）
  ↓
格式化 → lint → 类型 → 测试 → 构建
  ↓
同步文档（按 §8 矩阵）
  ↓
按 §7 拆分提交
```

### 检查清单

- [ ] 后端 `ruff format --check` / `ruff check` / `pyright` / `pytest` 通过。
- [ ] 前端 `npm run check` / `npm test` / `npm run build` 通过。
- [ ] 新增颜色 / 尺寸只在单一来源定义，组件没有裸值。
- [ ] 深浅两套主题都检查过；玻璃有 reduced-transparency 回退。
- [ ] 新交互有 hover / focus-visible；图标按钮有 `aria-label`。
- [ ] 文档已按 §8 同步；`changelog.md` 已追加本轮记录。
- [ ] 若改客户端协议：`docs/client-contract.md` 与前端 `client/` 测试已同步。
- [ ] 若改手机端：`cd mobile && flutter analyze && flutter test` 通过。
- [ ] 没有提交 `.env`、密钥、`data/`、`node_modules/`、`dist/`。
