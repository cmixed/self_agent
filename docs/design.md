# 设计说明（当前决策）

本文件记录界面**现在为什么是这样**。规范要求见
[`standards.md`](./standards.md)；历史改动见 [`changelog.md`](./changelog.md)。

## 1. 视觉方向

采用 self-web 的 **Mica Alt** 材质语言：深色是墨绿底 + 青灰面板，浅色是薄荷底 +
青白面板。两套主题不是「同一个灰加白」，而是同一条公式的两个曝光档：

| | 底色 | 面板 | 关系 |
| --- | --- | --- | --- |
| 深色 | `#0c1714` | `#1c2a30` | 色相差 ≈34°，亮度比 ≈1.20:1 |
| 浅色 | `#d0e2db` | `#f2f8f9` | 色相差 ≈38°，亮度比 ≈1.20:1 |

层次来自**色相 + 明度双差**，不是靠加阴影。只有一套青绿强调色，不再保留第二强调色。

## 2. 颜色三层

```text
theme/config.ts        色板：TEAL / ACCENT / SURFACE / STATUS
        ↓
AntD token             --ant-color-text / primary / success / border …
theme/cssVars.ts       --ws-surface-* / --ws-line / --ws-accent-* / --ws-chip-* …
        ↓
index.css 与页面       组件只读语义变量与角色，不写裸色值
```

- **色板**只在 `theme/config.ts` 定义；`buildThemeConfig(mode)` 把它映射成 AntD token。
- **角色**只在 `theme/cssVars.ts` 定义；`main.tsx` 在首次渲染前写入 `:root`，
  `useUiPreferences` 在主题切换时重写。`index.css` 保留一份同值兜底，供模块脚本
  执行前使用（`cssVars.test.ts` 会校验两边一致）。
- **组件**使用 `--ant-*` 表达文字 / 状态 / 边框语义，使用 `--ws-*` 表达材质与强调。

### 角色表

| 角色 | 用途 |
| --- | --- |
| `--ws-bg` / `--ws-glow-*` | 页面底色与两团静态柔光 |
| `--ws-surface-chrome` | 侧栏 / 顶栏 / 抽屉的标题栏层 |
| `--ws-surface-card` / `-hover` | 卡片正文层；hover 才透出真玻璃 |
| `--ws-surface-popover` | 浮窗 / 弹窗 / 抽屉的实色底 |
| `--ws-line` / `--ws-line-soft` | 分隔线与表格线 |
| `--ws-sheen` / `--ws-edge` / `--ws-rim` | 顶受光 / 接缝 / 面板 rim |
| `--ws-ink*` | 三档文字（实际正文仍优先 AntD 语义变量） |
| `--ws-accent-*` | 唯一强调色：实心 / 顶部 / 米白字 / 受光 / 渐变 / 淡底 |
| `--ws-chip*` | 可点胶囊与浅键的体、hover、受光 |
| `--ws-dock-*` | 浮坞托盘、浅键、顶光 |
| `--ws-scrim` / `--ws-shadow-*` | 遮罩与两级阴影 |
| `--ws-font-mono` | 数字、ID、键帽、计数、代码 |

### 强调色

```text
--ws-accent-fill: linear-gradient(180deg, 顶部, 实心)
--ws-accent-ink:  米白字（浅色 #f4faf8 / 深色 #f1f8f5）
--ws-accent-sheen: 实心块顶部 1px 受光
```

选中态是一块**实心**（tabbar、分类、板块切换），未选中态是一档浅体
（`--ws-chip`）。强调色不再用整圈边框表达。

## 3. 材质与边界

### 侧栏 / 顶栏

- 背景：`--ws-surface-chrome` + `blur(18px) saturate(150%)`。
- 边界：`border: 0`，用 `inset 0 1px 0 var(--ws-sheen)` 做顶受光，
  再用 `var(--ws-edge)` 做一线接缝。接缝不是描边，是「面在这里结束」。

### 卡片

- 背景：`--ws-surface-card`（深色 0.80 / 浅色 0.78）。
- 受光：`inset 0 1px 0 var(--ws-rim)`。
- 只有 `.ant-card-hoverable:hover` 才降不透明度并挂 `backdrop-filter`；
  静止时全站零每帧开销。
- 卡片内的表格透明，避免透出一块实色补丁。

### 浮坞

- 16px 托盘（不是 999px 胶囊），38px 浅键。
- 托盘边界由 `--ws-shadow-popover` + 顶光 + 一圈 rim 给出。
- 段间分隔线用「透明 → 线色 → 透明」的渐变，两端淡出。
- 键在 hover / 当前态才浮出 `--ws-dock-key`；默认透明。
- 内容区底部预留 72px，避免最后一行被盖住。

### 弹窗 / 抽屉

- 玻璃底取 `--ws-surface-popover` 的 88–90%，加 20px 模糊。
- 边框改为 rim + 顶受光；遮罩统一 `--ws-scrim`。
- 快捷键帮助是更强的玻璃层：左上受光 + 右下品牌光斑。
- Dropdown / Select / Tooltip 保持不透明。

## 4. 按钮与胶囊

- 默认按钮：`--ws-chip` 体 + `inset 0 1px 0 var(--ws-chip-sheen)`，
  边框透明；hover 加深到 `--ws-chip-hover`。
- 主按钮：AntD `primary`，顶部受光 `--ws-accent-sheen`；不画投影。
- tabbar 未选中：`--ws-chip` 体 + 受光；选中：`--ws-accent-fill` + `--ws-accent-ink`。
- 知识库分类、共享聚焦胶囊、任务胶囊同一套语言。
- 状态胶囊保留语义底色（成功 / 失败 / 警告），但不再叠整圈彩色边框。
- 例外：输入框、焦点环、代码角标保留边框；它们需要明确的可编辑 / 可定位边界。

## 5. 字体与排版

- 正文：系统无衬线，14px，行高 1.6。
- 阅读区：行高 1.75，最大 76ch，居中。
- 数字、任务 id、快捷键、计数、代码统一 `--ws-font-mono`。
- 页面标题 24px，分区标题 16px，说明 13px，脚注 12px。

## 6. 导航与搜索

固定分层（与 `AGENTS.md` §17 一致）：

```text
侧栏        一级页面 + 模型 / 账号 + 刷新
顶栏        页面标题 / 说明 + 展开时的页内搜索 + 可选板块切换胶囊
内容区顶部  PageTabs 分区标签
Dock        当前页操作 + 页内搜索 + 返回 / 帮助 / 主题 + 任务胶囊
设置        全局搜索入口（页面 / 知识库 / 快捷键）
```

- 页内搜索不占页面空间，收起或切页时清空关键词。
- 当前页没有搜索时 dock 按钮置灰，不做全局搜索兜底。
- 任务胶囊按可见宽度自适应；失败待查看 > 运行中 > 已完成 / 已终止。

## 7. 与 self-web 的刻意差异

| 项目 | self-web | 本项目 | 原因 |
| --- | --- | --- | --- |
| 组件库 | 纯 CSS | Ant Design | 表格、表单、上传、弹窗密度高，AntD 省去重复实现 |
| 输入框 | 体 + 受光 | 保留边框 | 可编辑控件需要明确边界，焦点态更可靠 |
| 状态色 | 中性为主 | 保留语义色 | 任务失败 / 校验警告需要一眼分辨 |
| 浮层 | 可玻璃化 | 保持不透明 | 浮层压在卡片上，透光会串色 |
| 动效 | 弹簧曲线 | 统一 120–160ms | 管理后台以稳定、可预期为先 |
| 图标 | 24×24 线稿 | AntD 图标 + 少量自绘 | 与组件库一致，减少维护面 |

## 8. 回退与可达性

- `prefers-reduced-motion: reduce`：动效时长归零，颜色与布局不变。
- `prefers-reduced-transparency: reduce`：侧栏 / 顶栏 / 卡片 / 浮坞 / 弹窗
  回退为不透明面板，保留受光边。
- `:focus-visible`：统一 2px 强调色焦点环，`outline-offset: 2px`。
- 图标按钮必须有 `aria-label`；纯装饰图形加 `aria-hidden`。
- 正文对比度优先于玻璃效果：文字压在柔光上读不清时，降低透明度而不是加深字色。

## 9. 加载态与页面常驻

「动画抖」通常不是动画问题，而是同一块区域先渲染了错的中间态。当前规则：

### 首帧

- 登录态：有令牌 + 缓存用户时先按已登录渲染，`fetchMe` 后台校验；
  没有缓存用户时才显示与外壳同形的 `AppBootSkeleton`，不再出现「全屏转圈 →
  整块壳」的跳动。
- 数据页：`loading` 初始为 `true`，空态只在 `loaded && 确实为空` 时出现；
  不允许先闪「还没有数据」再变表格。
- 骨架与真实内容同高：预设区按 6 个槽位渲染骨架；「你的资料」用同尺寸的指标条
  占位；「最近任务」预留 4 行；侧栏模型区固定 32px 高。
- 懒加载占位统一用 `PageSkeleton`，且**九页各自同构**，不再用通用两卡或
  40vh 居中 spinner：`page` prop 传目标页 key，每页一个专属骨架——
  workspace（创建大卡 + 三预设卡）、knowledge（左栏 + 右表格）、presets
  （PageTabs + 预设卡网格）、history（搜索条 + PageTabs + 表格卡）、skills
  （PageTabs + 两列技能卡）、memory（PageTabs + 无表头列表卡）、team
  （六项 PageTabs + 表格卡）、providers（表格卡 + 模板卡）、settings
  （PageTabs + 窄表单卡）。带分区的页面骨架必须含 tabbar 占位，否则替换时
  顶栏与内容区会错位。骨架块只用 `--ws-*` 角色，形态与真实内容对齐，
  切页时不跳高度。

### 页面常驻

访问过的页面保持挂载，切走只加 `is-hidden`（`display: none`），回来时：

- 不重新请求、不出现骨架、不重置筛选与滚动位置；
- 搜索占位、数字键 1–9、顶栏刷新只属于**当前活跃页面**
  （`PageActivity` + `usePageActive`）；隐藏页注册会互相覆盖，必须门控；
- `PageContainer` 的页面操作只从活跃页 portal 到 dock；
- 内容区滚动位置按页面分别记录（`pageScrollRef`），切页时恢复；
- 回到页面时用 `usePageActivated` 做一次**静默刷新**：不显示骨架，只补数据；
- 任务「已用时」只在工作台可见且任务运行时计时，页面隐藏即暂停。

### 预取

预取分三层，统一由 `pages/preload.ts` 与 `services/prefetch.ts` 管理：

1. **首屏**：有令牌时 `main.tsx` 立即预热默认工作台 chunk，与鉴权 / 壳渲染并行。
2. **空闲**：应用壳稳定后，先预热知识库 / 预设 / 任务历史，再补其余页面；
   同时预取类别、文档、知识库列表。`scheduleIdle` 会跳过 `saveData`、2G 与
   隐藏标签页。
3. **意图**：侧栏、顶栏板块切换、全局搜索结果 hover / focus 预热目标页；
   任务行、文档行、技能卡 hover 预热对应的详情 / 阅读器叠加视图。

预取失败不影响正常导航，真正进入时仍由 `React.lazy` 再加载一次。

## 10. 性能与后台任务

### 资源缓存

`services/resourceCache.ts` 为列表类数据提供 single-flight + 短 TTL 缓存：

- 文档 10s、类别 30s、知识库列表 30s；
- 上传 / 删除 / 移动文档、改类别、知识库 / 共享 / 分组成员变更后统一
  `invalidateResources()`，宁可多拉一次，也不长期读旧值；
- 预取与页面自身请求共用缓存，避免 `Task` / `Presets` / `Settings` /
  `KnowledgeBase` / `Skills` 各拉一份。

### 可见性

- `TaskRunProvider` 的 5s / 30s 轮询在标签页隐藏时暂停，`visibilitychange`
  回到前台立即补一次。
- 任务历史、工作台「最近任务」只在页面活跃时响应 `tasksVersion`；隐藏期间的
  变化由 `PageActivity` 的活跃态切换补一次，不重复请求。
- 已用时、搜索注册、数字键、顶栏刷新与 dock 操作都只属于活跃页。

### 状态订阅

`TaskRunProvider` 拆成五组上下文：

- `TaskList`：运行中 / 待查看任务、当前观察 id、胶囊参数、`tasksVersion`；
- `TaskForm`：输入框、深度、技能、输出方式、原文文档；
- `TaskDraft`：流式正文增量（只由活跃工作台的 `LiveDraft` 订阅）；
- `TaskRunState`：当前观察任务的进度、日志、章节、结果；
- `TaskActions`：运行 / 续跑 / 重跑 / 终止 / 复制 / 下载。

侧栏、设置、任务历史、详情页只需要列表或动作上下文，不再因为每一条写作事件
跟着重渲染；`useTaskRun()` 保留为四组合并的兼容入口，新代码按需使用细分 hook。

### 检索缓存

`Retriever` 在进程内做短 TTL LRU（默认 60s / 64 条），key 包含：

```text
query + top_k + document_ids（冻结范围）+ Embedding 签名 + ChromaStore 版本
```

`ChromaStore` 在文档新增 / 删除 / 元数据更新时自增版本，旧命中立即失效。
缓存返回副本，调用方修改结果不会污染下一次检索。`RETRIEVAL_CACHE_TTL_SECONDS=0`
可关闭。

### 流式正文

- Writer 在 SSE 任务中调用 `chat_stream`，Provider 把正文增量写入当前任务的
  token sink；TaskService 合并约 80 字 / 50ms 后推送 `writer_token` 事件。
- 只推送正文，不推送思考内容；Provider 不支持流式时回退为非流式，一次性交付
  全文，事件结构不变。端点若不在流式响应里返回 usage，日志只提示一次，token
  用量可能被低估。
- 前端按章节追加到实时草稿，`writer_completed` / 失败 / 取消时清空。

### 后端

- 启动后后台线程预热 Embedding 模型（`EMBEDDING_WARMUP`），避免首次检索在
  事件循环里加载模型；工厂用锁保证预热与首请求只构造一个实例。
- SQLite 连接启用 WAL + `synchronous=NORMAL` + `busy_timeout`，并为
  `task_runs(task_id, attempt_no DESC)` 建复合索引。
- JSON 响应启用 gzip（`minimum_size=1024`，排除 `text/event-stream`、PDF 与二进制附件）。

## 10. 资料集与权限矩阵的交互

- 知识库页 PageTabs 第三项「资料集」承载 `CollectionPanel`：上方新建卡，
  下方每个资料集一张卡（名称、说明、库标签、加库 / 批量授权 / 编辑 / 删除）。
  资料集只组织库，卡片说明里明确"权限仍按库结算，撤销在知识库页"。
- 批量授权弹窗复用共享对话框的四档能力语义：检索恒定开，列表 / 原文 / 编辑
  按"高能力自动补齐低能力"联动；提交后逐库展开成普通共享，成功失败分别计数。
- 团队管理页 PageTabs 第六项「权限矩阵」承载 `PermissionMatrixPanel`：
  选成员后以表格列出「库 / 文档 × 检索 / 列表 / 原文 / 编辑」，逐行勾选后
  一次提交。检索列不可取消（能力包含关系）；脏行数显示在保存按钮上。
  说明文字点明"通过分组获得的权限需到共享记录撤销"，避免并集语义误解。
