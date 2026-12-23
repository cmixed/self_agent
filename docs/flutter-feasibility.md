# 前端迁移 Flutter 的可行性评估

> 评估对象：当前 React Web 前端（`frontend/`）是否值得改用 Flutter，
> 以一套代码同时交付 **Web、Android、Windows** 三个端。
> 结论基于 2026-12-23 的仓库代码与公开生态资料。
>
> **实施进展**：已按本文推荐的方向 A 落地 `mobile/` 精简 Android 版（Flutter 3.50，
> 只做登录 / 任务 / SSE 进度 / 结果 / 历史）。PoC 的代码与测试已跑通，但还没有
> 可用的 Android 真机 / 模拟器做端到端验收；平台能力结论仍需在目标设备复验。

## 1. 结论

**技术上可行，但属于「重写」而不是「重构」，Web 端是最大风险点。**

- 后端边界对 Flutter 友好：纯 HTTP JSON + Bearer 鉴权 + `text/event-stream`，
  没有 WebSocket、没有浏览器专有协议；任务执行已经与连接解耦
  （`docs/architecture.md` §4.7），移动端切后台 / 断网后可以重连。
- 现有前端约 2.8 万行 TypeScript / TSX（含测试），10 个主页面 + 登录页 + 多个叠加视图，
  依赖 AntD、React Markdown、拖拽排序、快捷键、CSS 玻璃材质与大量响应式布局。
  **这些代码无法复用到 Flutter**，只能复用后端与协议契约（`docs/client-contract.md`）。
- Android / Windows 端可行性较高；**Flutter Web 是短板**：
  较新的 Flutter 已移除 HTML renderer，只剩 CanvasKit / Skwasm（依赖 WASM / WebGL），
  首次加载与兼容性成本更高；SSE 在浏览器上的流式行为还取决于 HTTP 适配器
  （默认基于 XHR 的适配器会缓冲到连接结束，不能直接拿来做任务进度）。
- **推荐**：短期保留 React Web，Flutter 先做 Android / Windows（或只做 Android），
  两者共享后端与协议契约。如果「一套代码覆盖三端」是硬性要求，先做一个
  2–4 天的最小技术验证（§4），通过后再决定是否重写 Web。

## 2. 现状盘点（需要重写的规模）

| 模块 | 现状 | Flutter 对应物 | 迁移难度 |
| --- | --- | --- | --- |
| 应用壳 / 导航 | 11 个懒加载页面、侧栏 + 顶栏 + dock + 搜索 + 快捷键 + 任务胶囊 | `MaterialApp` + `go_router`（或自管 Navigator）+ 自定义壳 | 中高 |
| 工作台 | 1695 行，SSE 任务进度、章节流式草稿、预设、检索范围、选项记忆 | 任务订阅 store + 流式草稿 + 表单 | 最高 |
| 知识库 | 1540 行，上传、类别、知识库、共享、导入导出、收集/权限 | 上传 / 列表 / 表单 / 导入预览 | 高 |
| 技能 / 预设 / 历史 / 记忆 | 1129 / 691 / 428 / 560 行 | CRUD + 导入导出 + Markdown | 中高 |
| 团队 / 接入 | 1427 + 104 行，成员、分组、共享审批、权限矩阵、MCP/AI 助理 | 高权限表单与表格 | 高 |
| 模型服务 / 设置 | 655 / 862 行，Provider 管理、主题、本地偏好清理 | 表单 + 本地偏好 | 中 |
| 登录 / 账号 | 845 行，密码 / 邮箱验证码 / 找回 / 注册 / 保存账号 | 表单 + 安全存储 | 中 |
| 任务流协议 | `src/client/sse.ts` + `state/taskRun.tsx`（1428 行） | Dart 客户端内核 + 状态管理 | 高 |
| 前端测试 | 24 个文件 214 个用例（纯逻辑 / 状态 / 主题） | Dart 单测 + widget test + golden | 中 |

后端与数据库不需要重写：`backend/app/`、`data/`、权限模型、任务编排全部复用。
真正共享的是 **HTTP 协议与事件契约**，不是 UI 代码。

## 3. 平台能力矩阵

| 能力 | Web 参考实现 | Flutter 方案 | 风险 / 备注 |
| --- | --- | --- | --- |
| REST JSON + Bearer | `fetch` + `authFetch` | `dio` / `http` + 拦截器 | 低；注意 401 清理会话、错误体解析 |
| SSE（POST 流式） | `fetch` + `ReadableStream` | 原生 `dio` 流式响应；Web 需 fetch 适配器（如 `fetch_client` 或兼容层） | **高**；默认浏览器 XHR 适配器会整包缓冲，必须 PoC |
| 事件解析 | `SseParser`（纯逻辑，已单测） | 在 Dart 重写同规范解析器 | 低；按 `docs/client-contract.md` §4.2 |
| 任务生命周期 | 运行中 / 已终止、重连、轮询差分 | Riverpod（或 Bloc）store + 生命周期观察 | 中；移动端切后台要主动重连并补拉详情 |
| 上传（multipart + 进度） | `FormData` / `XMLHttpRequest` | `dio` + `MultipartFile` + `onSendProgress` | 中；Web 端大文件进度与取消需验证 |
| 下载 / 导出 | `Blob` + 临时 `<a>` | 原生文件选择器 / 应用目录；Web 用浏览器下载 | 中；中文文件名与 `Content-Disposition` 要验证 |
| Markdown 渲染 | `react-markdown` + GFM | 仍在维护的 Markdown 包 | 中高；`flutter_markdown` 已停止维护，需评估社区 fork |
| 主题 / 材质 | AntD token + `--ws-*` + CSS | Material 3 `ColorScheme` + 自定义 token | 中高；当前 `theme/config.ts` 是单一来源，需抽跨端 token |
| 响应式布局 | CSS 断点 + 侧栏 / 顶栏 / dock | `LayoutBuilder` / `MediaQuery` + 自适应壳 | 中高；三端窗口尺寸差异大 |
| 快捷键 | `hotkeys.ts` + DOM 事件 | `Shortcuts` / `Actions` | 中；Web / Windows 键盘差异需实测 |
| 文件选择 / 头像 | `<input type=file>` | `file_selector` 等插件 | 中；Web / Android / Windows 权限不同 |
| 令牌保存 | localStorage / sessionStorage | `flutter_secure_storage`（或平台等价物） | 中；Web 上安全存储能力有限，需按端区分 |
| 本地偏好 | localStorage | `shared_preferences`（Web 为 localStorage） | 低 |
| 剪贴板 | `navigator.clipboard` | `Clipboard` / 平台插件 | 低 |
| 中文输入 / 字体 | 浏览器与系统字体 | Flutter 文本输入 + 字体回退 | 中；需在 Windows / Android 实测 IME |
| 可访问性 | 语义 HTML + `aria-label` | Flutter Semantics | 中；Web 辅助技术支持需单独验收 |

### 3.1 Flutter Web 的具体限制

1. **渲染器**：HTML renderer 已被移除，生产构建走 CanvasKit / Skwasm
   （WASM + WebGL；WebGL 初始化失败时可能退化到 CPU 软件渲染，性能与部分图形能力
   会受影响，也已出现过相关引擎问题）。首屏还会额外加载引擎资源（数 MB 量级），
   并且没有回退到 HTML / DOM 渲染的路径。
2. **SSE**：必须使用基于 fetch / ReadableStream 的 HTTP 适配器。
   `package:http` 的浏览器客户端基于 XMLHttpRequest，不能流式读取响应；
   `dio` 默认浏览器适配器同样有整包缓冲问题。若选错适配器，任务不会逐段刷新，
   用户会以为「任务卡住」。
3. **文件与系统能力**：不能用 `dart:io`；下载、文件选择、剪贴板都要走浏览器 API
   或插件，并核对插件对 Web 的支持。
4. **首屏与包体**：对内部知识库应用不是 SEO 问题，但弱网下首屏明显慢于当前
   Vite 拆包后的 React 应用；需要评估启动体验。
5. **视觉一致性**：当前 UI 有较多 CSS 细节（Mica Alt 材质、顶受光、dock、
   玻璃回退、reduced-motion）。Flutter 能实现，但要付出额外设计还原成本，
   并且 Web 的 `backdrop-filter` 性能在低端设备上要验证。

### 3.2 Android / Windows

- **Android**：任务在服务端执行，客户端切后台 / 被杀后可用
  `GET /api/tasks/{id}/stream` 重连或拉详情；不需要客户端保活 Agent。
  需要处理网络切换、HTTPS（明文 HTTP 需显式配置）、令牌安全存储与系统返回键。
- **Windows**：桌面窗口、文件对话框、长连接、安装包 / 签名 / 升级策略需要单独排期；
  当前项目没有桌面端分发与自动更新设施。
- 两端与 Web 的主要差异在 **存储、文件、网络生命周期**，不在业务协议。

## 4. 先做的技术验证（Go / No-Go）

在做任何大规模迁移前，用 2–4 天做一个只覆盖风险点的 Flutter PoC：

1. 在 Chrome、Android、Windows 上分别跑通
   `POST /api/tasks/stream`，确认 `writer_token` **逐段到达**，不是终态一次性刷出。
2. 上传一个 50–100MB 的 zip / 文档，确认进度回调、取消、失败重试与错误体展示。
3. 下载知识库导出包与 Markdown，确认中文文件名、保存位置、权限。
4. 令牌存安全存储，重启应用后自动登录，`401` 时清会话回登录页。
5. 中文 IME 输入 + Markdown（表格 / 代码块 / 引用链接 / 长文滚动）。
6. 任务运行中切后台 / 杀进程 / 断网，再打开应用重连；验证 `GET /stream` 回放与
   终态兜底。
7. Web 首屏（CanvasKit）在目标机器与网络下的加载时间；窗口宽度 768–1440 的布局。
8. 文件选择器选取头像 / 技能 zip / 知识库 zip 的多端行为。

PoC 任一关键项失败，就应重新评估「统一三端」的目标，而不是在迁移中途补救。

## 5. 方案对比与建议

| 方案 | Web | Android | Windows | 代码复用 | 风险 | 建议 |
| --- | --- | --- | --- | --- | --- | --- |
| A. 保留 React Web + Flutter Android / Windows | 现有 | Flutter | Flutter | 后端 + 契约；UI 两套 | 低 | **推荐**：不牺牲已成熟的 Web 体验，Flutter 聚焦原生端 |
| B. Flutter 重写三端 | Flutter | Flutter | Flutter | UI 一套（Dart） | 中高（Web） | 仅在「统一客户端代码」是硬要求且 PoC 通过后采用 |
| C. 只把 Flutter 作为 Web 替代 | Flutter | 不涉及 | 不涉及 | — | 高 | 不建议：Web 是 Flutter 最弱的一环，收益最低 |

如果选 A，Flutter 端可以先做 Android 的登录、工作台（任务 + 进度 + 结果）与知识库
三个核心页面，再补团队 / 接入等桌面/管理型页面；Web 继续承担日常完整功能。
如果选 B，应分阶段替换并保留旧 Web 作为回退，而不是一次性下线。

## 6. 粗略工作量（仅供决策，不是排期承诺）

以一名熟悉 React 与 Flutter 的前端工程师估算：

| 工作包 | 人周（粗估） |
| --- | --- |
| API 客户端 / 鉴权 / SSE 解析 / 安全存储 | 1.5–2.5 |
| 设计 token 跨端化 + Flutter 基础组件（壳 / 导航 / 主题 / 响应式） | 2–3 |
| 登录 / 账号 / 设置 / 本地偏好 | 1.5–2.5 |
| 工作台（提交、SSE、章节进度、结果、预设、检索范围） | 3–5 |
| 知识库（上传、类别、共享、导入导出） | 2.5–4 |
| 历史 / 记忆 / 技能 / 预设 | 2–3 |
| 团队管理 / 权限矩阵 / 接入与自动化 | 2.5–4 |
| Windows / Android 平台适配（文件、存储、网络生命周期、打包） | 2–3 |
| Flutter 测试、CI、图标 / 启动图 / 发布 | 1.5–2.5 |
| **合计** | **约 18–30 人周（现有 Web 全功能对齐）** |

如果只做 Android / Windows 核心页面（登录、工作台、知识库、历史），可先控制在
约 6–9 人周。任何估算都要以 §4 的 PoC 结果为准。

### 6.1 如果由 AI 主导重写

> 以下是 2026-12-23 的估算，不是报价承诺。token 用量按「约 3 万行 Dart 成品
> （含测试与返工）」估计，模型价格会变化，动手前以官方价目为准。

| 范围 | 人工投入（规格 / 验收 / 设备） | AI 生成与迭代 | 墙钟（1 人 + AI） |
| --- | --- | --- | --- |
| PoC | 1–3 人天 | 数小时 | 2–4 天 |
| Android / Windows 核心页 | 2–3 人周 | 1–2 周 | 2–4 周 |
| Web / Android / Windows 全功能对齐 | 4–8 人周 | 2–4 周 | 4–8 周 |

- 上表按「AI 让编码环节提效 3–5 倍、人工仍负责规格、评审和真机验收」保守估算。
  不要把 AI 当成只需一句提示、零人工验收的交付方式。
- 跨语言迁移是 AI 相对擅长的任务：原实现就是规格，编译器与测试给出对错信号。
  作为参照，一个 71.6 万行 Flutter 工程用 AI 迁移成原生双端，报告约 2.5 人年
  （人工基线约 51 人年）、token 约 7 万美元；但那是大团队、长期流水线与
  百万行规模，不能直接按同等倍数套到本项目
  （[案例](https://juejin.cn/post/7682968536332697646)）。
- **真正的瓶颈是验收**：Android / Windows 真机、中文 IME、Web 首屏、文件保存、
  视觉还原和权限边界都要人确认；AI 生成的测试还可能和实现共享同一个误解。

按「30–100M 输入 token + 2–6M 输出 token」（含上下文重复读取、修复循环与测试）
估算的纯模型费用：

| 模型 / 方案 | 参考单价（每百万 token） | 全功能重写估算 |
| --- | --- | --- |
| DeepSeek Flash | 输入缓存命中 0.02–0.04 元、未命中 1–2 元；输出 4–8 元（空闲 / 高峰） | 约 30–300 元 |
| DeepSeek V4 Pro | 输入缓存命中 0.15–0.30 元、未命中 4.5–9 元；输出 13.5–27 元 | 约 200–1,000 元 |
| Claude Sonnet / Opus API | Sonnet 约 $2/$10，Opus 约 $4/$20（输入 / 输出） | 约 $100–600 |
| Claude Code 订阅 | Pro $20、Max $100、Ultra $200 每月 | 约 $40–600（按 2–3 个月） |
| 百万行案例参照 | 约 $62 / 千行成品 | 按 3 万行线性折算约 $1,900；这是高强度流水线口径，不是本项目预测 |

（DeepSeek 价格来源：<https://api-docs.deepseek.com/zh-cn/quick_start/pricing/>；
Claude 方案与 API 价格来源：<https://benchlm.ai/claude/pricing-plans>，
读取日期 2026-12-21。）

**结论**：用 DeepSeek Flash 时，重写的 token 费用大概率在几百元以内；
换 Claude 等模型或订阅，费用约几百到几千元。与 4–8 周的人工验收时间相比，
token 费用通常是零头。控制成本的关键不是选便宜模型，而是：

- 按「页面 × 层」拆分任务，避免把整个模块塞进上下文；
- 给修复循环设轮次上限与「连续无进展即停止」；
- 把验收写成脚本 / 测试（编译、静态检查、契约测试），不要只靠模型自述完成；
- 先做 §4 的 PoC，再决定是否值得投入全量重写。

上述费用不含人工、设备、CI 与应用后续运行的模型费用。

## 7. 对现有系统的前提要求

这些是 Flutter 落地前比 UI 重写更先要确认的事项：

1. **协议稳定性**：`docs/client-contract.md` 已把任务事件、鉴权、错误与本地状态
   边界写清楚；后续新增字段保持可选，破坏性修改需要显式升级策略。
2. **OpenAPI 作为模型来源**：Flutter 的 DTO 应由 FastAPI `/openapi.json` 生成
   （如 `openapi-generator` 的 Dart 目标）或做等价校验，不要手抄一份类型后漂移。
   任务 SSE 事件没有完整的 OpenAPI 表达，仍需按契约单独实现与测试。
3. **CORS / HTTPS**：Flutter Web 若单独域名托管，需要把 origin 加入
   `CORS_ORIGINS`；Android / Windows 直连后端时应使用 HTTPS。
4. **主题 token 跨端**：当前色板与材质角色只在 `frontend/src/theme/config.ts` /
   `cssVars.ts`；若新增 Flutter 端，应把色板抽成语言无关的 token 源（或生成
   Dart 常量），否则两套 UI 必然分叉。
5. **CI 门禁**：Flutter 端引入后需要单独增加 `flutter analyze` / `flutter test`
   job；在此之前不要把 Flutter 依赖加进现有 `frontend/` 工程。

## 8. 结论摘要

- **可行**：协议简单、任务执行已在服务端解耦、Android / Windows 生态成熟。
- **不是小改**：现有约 2.8 万行 TS 代码不能复用；这是重写，时间和设计成本要计入。
- **最大不确定性在 Flutter Web**：SSE 流式、首屏引擎体积、Markdown 与视觉还原。
- **建议路线**：保留 React Web，Flutter 先覆盖 Android / Windows；要求统一三端时，
  先做 §4 的 PoC，再决定全量重写。现有 Web 与后端继续作为功能基线（golden path）
  和回退方案。

## 9. 参考资料

- Flutter Web 平台说明：<https://docs.flutter.dev/platform-integration/web>
- Flutter 桌面端支持：<https://docs.flutter.dev/platform-integration/desktop>
- `package:http` 浏览器客户端（基于 XHR，不能流式读取响应）：
  <https://pub.dev/documentation/http/latest/browser_client/BrowserClient-class.html>
- `fetch_client`（基于浏览器 fetch，可用于流式响应）：
  <https://pub.dev/packages/fetch_client>
- `flutter_markdown`（已停止维护，需评估社区替代）：
  <https://pub.dev/packages/flutter_markdown>
