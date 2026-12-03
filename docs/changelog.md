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
