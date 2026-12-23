# 客户端协议契约（Web / Flutter / 其它端）

本文件是「一个客户端接入本项目后端」时必须共同遵守的**协议与边界**，
面向后续的 Flutter / 桌面 / 移动客户端。它不重复后端实现细节，只说明
契约在哪里、哪些行为由服务端保证、哪些状态由客户端自己负责。

## 1. 单一来源

| 信息 | 唯一来源 |
| --- | --- |
| 后端路由与 Pydantic Schema | `backend/app/api/`、`backend/app/models/`；运行中可读 `GET /openapi.json` |
| 任务事件与终态语义 | `backend/app/services/task_service.py`、`backend/app/api/tasks.py` |
| 对外接口（API Key） | [`docs/api.md`](./api.md) |
| 权限语义 | `AGENTS.md` §4.1 / §11 / §13，`backend/app/services/access.py` |
| 前端实现参考 | `frontend/src/client/`（配置 / SSE / 存储）、`frontend/src/services/`（接口调用） |
| 前端 DTO | `frontend/src/types/api.ts`（字段名与后端 snake_case 一致） |
| 手机端实现参考 | `mobile/lib/core/`（API / SSE / DTO）、`mobile/lib/state/`（任务事件归并） |

后端只提供 **HTTP JSON + SSE + multipart 文件上传**，不提供 WebSocket，
也没有需要客户端实现的长轮询协议。客户端不直接访问 ChromaDB、SQLite
或 `data/` 目录；所有业务读写与权限判定都经过 API。

## 2. 网络与配置

- Web 默认同源 `/api`：开发时由 Vite 代理，容器中由 nginx 反代。
- 其它端必须把 API 前缀配置成完整地址（如 `https://kb.example.com/api`），
  不要假设同源；Web 实现的入口是 `frontend/src/client/config.ts` 的
  `configureApiBase()` / `apiUrl()`，测试里用 `resetApiBase()` 恢复默认值。
- 手机端默认前缀 `http://10.0.2.2:8000/api`（Android 模拟器），登录页可改并在
  本地持久化；也可用 `--dart-define=API_BASE_URL=...` 指定构建期默认值。
- 非本机部署必须走 HTTPS；原生客户端不触发 CORS，Flutter Web 若与后端不同源，
  需要把前端 origin 加入后端 `CORS_ORIGINS`。
- 请求体与响应体字段一律 **snake_case**；时间为 UTC 的 ISO 8601 字符串
  （`+00:00`），客户端展示时转换为本地时区。
- 除上传 / 导入的 multipart 请求外，JSON 请求带
  `Content-Type: application/json`。multipart 不要手写 boundary。
- 列表接口的 `limit` 等分页参数以实际路由签名为准；没有全局游标协议。

## 3. 鉴权

### 3.1 站内会话

```text
POST /api/auth/login  {account, password}
  → {token, expires_at, user}
POST /api/auth/register / POST /api/auth/email-login/confirm
  → 与登录相同
```

后续请求带 `Authorization: Bearer <token>`。`GET /api/auth/me` 可用于启动时
校验令牌。收到 `401` 时应清除本地会话、回到登录页；不要把过期令牌当缓存。

公开端点（无需令牌）包括 `GET /api/auth/config`、注册 / 登录、找回密码与
验证码登录的 request / confirm、`POST /api/auth/email-login/hint`。
管理员页面（团队管理、接入与自动化）在界面上按角色过滤入口，服务端仍逐个端点校验。

### 3.2 对外接口（不属于 App 会话）

`/api/v1/*` 供外部系统用 `X-API-Key` 提交任务、轮询与取回 Markdown，
细节见 [`docs/api.md`](./api.md)。App 不应把站内登录令牌与 API Key 混用。

### 3.3 令牌与密码的本地保存

- Web 参考实现把令牌放在 localStorage（自动登录）或 sessionStorage
  （仅本次会话）；自动登录关闭时，令牌在会话结束后失效。
- **原生端必须用平台安全存储保存令牌**（Android Keystore / Windows DPAPI 等），
  不要照搬 Web 的明文 localStorage 方案；会话令牌与 UI 偏好分开存放。
- Web 的「记住密码」是本地便利，明文保存在本机；原生端不建议持久化密码，
  只保留「记住账号」。详见 §6。

## 4. 任务协议

### 4.1 提交与订阅

| 动作 | 接口 | 说明 |
| --- | --- | --- |
| 新建并订阅 | `POST /api/tasks/stream` | 响应 `text/event-stream`；请求体同 `TaskRequest` |
| 观察已有任务 | `GET /api/tasks/{id}/stream` | 先回放服务端事件缓冲，再跟随实时事件；缓冲已淘汰但库里有记录时合成一次终态；都没有则 404 |
| 继续生成 | `POST /api/tasks/{id}/resume` | 复用同一 `task_id` 与 checkpoint；无检查点返回 409 |
| 重新生成 | `POST /api/tasks/{id}/rerun` | 同 query 新建一次运行，原记录保留 |
| 取消 | `POST /api/tasks/{id}/cancel` | 终止语义由服务端补发 `task_cancelled` |
| 轮询列表 | `GET /api/tasks?limit=&status=&output_mode=` | 运行中任务附带 `stage` / `message` |
| 读取详情 | `GET /api/tasks/{id}` | 终态结果的持久化版本（刷新 / 重新连接后的兜底） |
| 读取状态摘要 | `GET /api/tasks/{id}/state` | checkpoint 的结构化摘要 |
| 批量删除 | `POST /api/tasks/delete` | 运行中任务跳过；不存在的任务不区分「不存在」与「无权限」 |
| 邮件发送 | `POST /api/tasks/{id}/email` | 只允许当前用户自己的已完成且有正文的任务 |

提交体核心字段：

```json
{
  "query": "根据我的资料写一篇 RAG 技术综述",
  "depth": "auto",
  "use_skills": false,
  "retrieval_mode": "all",
  "output_mode": "generate",
  "scope": {"category_ids": [], "document_ids": []},
  "verbatim_document_id": null
}
```

- `retrieval_mode`：`all` / `selected` / `none`。`selected` 必须至少有一个类别或
  文档，否则返回 409；`none` 完全不检索。旧客户端缺省时按「scope 非空 =
  selected，否则 all」推断。
- `output_mode`：`generate` / `verbatim`；请求还可传 `auto`，由服务端判定后
  落库为具体值。`verbatim` 不进入生成流程，正文由服务端从原文件确定性插入。
- `depth`：`auto` / `brief` / `longform`，不是模型参数而是前端选项；
  `direct` 是运行期路由结果，不出现在提交枚举里。
- 检索范围在提交时冻结并随 checkpoint 持久化；续跑沿用，重新生成按原记录的
  用户原始选择恢复。

**执行归属后端**：浏览器断开、切换页面、移动端切后台都只取消订阅，不取消任务。
新客户端不得在断开连接时调用 cancel；要停止任务必须显式调用 cancel。

### 4.2 SSE 线格式

服务端每帧固定输出：

```text
data: {"task_id":"…","event":"writer_started","status":"running","message":"…"}\n\n
```

每帧是一个 JSON 对象（`TaskEvent`），`event` 字段才是事件名；不要依赖 SSE 的
`event:` 行。解析时按 SSE 规范兼容 chunk 拆分、CRLF / LF、多行 `data:` 与注释行。
Web 参考解析器是 `frontend/src/client/sse.ts` 的 `SseParser`。

### 4.3 事件族与状态机

客户端状态机至少应为：

```text
idle ──submit/observe──► running ──task_completed──► completed
                                  ├─task_failed────► failed
                                  └─task_cancelled─► cancelled
failed / cancelled ──POST resume──► task_resumed（带进度快照）──► running
```

事件分四类，客户端只渲染结构化阶段，不渲染模型隐藏 Chain-of-Thought：

1. **任务生命周期**：`task_started`（带 `profile` / `mode` / `output_mode` /
   `retrieval_mode`）、`task_resumed`（带进度快照：plan / outline / sources /
   chapters_written）、`task_completed`、`task_failed`、`task_cancelled`。
2. **节点阶段**：`answer|planner|researcher|skills|outline|writer|validator|summarizer`
   的 `_started` / `_completed`。`writer_started` / `writer_token` /
   `writer_completed` 按章节（`step = chapter_N`）推进；`writer_token.text`
   只是**正文增量**，章节完成后清空，最终正文以 `task_completed.result.final_answer`
   为准。
3. **执行细节**：`retrying`（`target`、`suggested_action`、`exhausted`）、
   `skill_started` / `skill_completed`、`verbatim_started` /
   `verbatim_selected` / `verbatim_completed`、`planner_completed`、
   `researcher_completed`（带 `sources` / `retrieved_count`）、`outline_completed`
   （带 `outline` / `writing_budget`）、`validator_completed`（带 `passed` /
   `issues` / `target`）。
4. **终态之后的副作用**：`memory_started`、`memory_updated`。任务完成事件之后
   仍可能补发，客户端必须在收到 `task_completed` 时先结束「运行中」状态，
   不要让记忆提取阻塞终态；之后可再更新记忆提示。

`task_completed.result` 是终态结果的完整快照（`final_answer`、`sources`、
`validation`、`failed_chapters`、`retrieval_mode`、`scope`、`memory_updates`、
`usage` 等）。运行中的局部状态只是预览，不能当作持久结果。

### 4.4 连接、重连与轮询

- 新任务 / 续跑 / 重跑都在后台 `asyncio.Task` 中执行，请求只订阅事件通道。
- 连接中断后用 `GET /api/tasks/{id}/stream` 重连：通道存在（运行中或刚结束）
  会回放缓冲；已淘汰但 SQLite 有记录会合成一条终态；都没有则 404，此时改用
  `GET /api/tasks/{id}` 读取历史结果。
- 事件缓冲在服务端进程内存中，进程重启后运行中的记录会被标记为
  `cancelled`（`error_type=interrupted`）；客户端不能假设重启后还能继续跑。
- 运行中建议轮询 `GET /api/tasks?limit=20`（Web 实现为有任务时 5s、空闲 30s），
  对客户端已知任务做差分，把两次轮询之间结束的短任务也转入终态；
  不能只看 `status=running` 而漏掉已完成任务。
- 取消后要等待 `task_cancelled` 终态事件，不要以本地断开连接作为「已终止」。

### 4.5 失败与重试

任务失败会推送 `task_failed` 并落库；重试预算有限（`MAX_RETRIES`，每章独立），
耗尽后任务仍可正常收尾并标注未通过章节。客户端不要把重试次数当作无限循环，
也不要在 `task_failed` 后自动重提同一任务；「继续生成 / 重新生成」由用户显式触发。

## 5. 数据与错误契约

- 常见错误体（业务异常）：
  `{"error": "...", "error_type": "...", "detail": "...", "task_id": "..."}`；
  FastAPI 校验 / 路由错误可能只有 `detail`。客户端要把 `detail` 作为可读文案、
  `error_type` 作为分类、`task_id` 用于关联；不要把响应体或 traceback 直接展示。
- Web 的 `ApiError` 读取 `status` / `errorType` / `taskId`；其它端应保留同样的
  三件信息。404 常用于「不存在或无权限」，客户端不得据此探测他人资源。
- 导入导出统一为「预览 + 确认」：预览 token 存服务端进程内存（TTL 10 分钟），
  确认后一次性消费；取消或过期不写入任何数据。公共错误包括
  `import_package_invalid`（422）、`import_package_too_large`（413）、
  `import_preview_expired`（409）。
- 文件上传：知识库导入上限 100MB、完整备份上限 300MB；头像只接受
  PNG / JPEG 且 ≤ 2MB。客户端应显示上传进度并允许取消。
- 导出响应用 `Content-Disposition` 给出文件名；下载实现见 §6。
- 旧记录可能缺新字段：客户端对所有新增字段按可选值处理；不要因缺字段让整页失败。

## 6. 客户端本地状态与平台映射

### 6.1 归属

| 状态 | 位置 | 备注 |
| --- | --- | --- |
| 登录令牌 / 会话 | 客户端安全存储（Web 为 localStorage / sessionStorage） | 服务端校验为准；401 清理 |
| 已保存账号 | 客户端本地 | Web 可存明文密码，原生端只建议存账号 |
| 任务提醒参数、记住执行选项、已查看任务 id | 客户端本地 | 对应 Web localStorage `agent.*`；不进 SQLite 偏好表 |
| 主题、板块切换胶囊、单人模式 | 客户端本地 | 对应 Web `self-agent.*` |
| LLM Provider 选择与自定义 Provider | 服务端 | `settings` / `providers` 接口 |
| 长期偏好与记忆、任务、知识库、技能、共享 | 服务端 | 客户端只读缓存，不作权限依据 |

Web 的 localStorage 键（实现参考，不是跨端必须同名）：

```text
kb-agent.auth.token / .user / .accounts / .auto_login
agent.taskOptions / .pillSettings / .finishedTasks.ack / .email.recipient
self-agent.theme / .page-switcher / .solo-mode
```

### 6.2 Web 参考实现到原生端的对应

| 能力 | Web 参考 | 原生 / Flutter 注意 |
| --- | --- | --- |
| API 前缀 | `client/config.ts`，默认 `/api` | 启动时设为完整 URL |
| JSON 请求 | `fetch` + `authFetch`（自动 Bearer、401 清理） | 请求拦截器；统一错误映射 |
| SSE | `fetch` + `ReadableStream` + `SseParser` | 必须有流式 HTTP 适配器；Web 上默认 XHR 客户端会缓冲到连接结束 |
| 上传 | `FormData` / XHR 进度 | multipart + 进度回调 + 取消 |
| 下载 | `Blob` + 临时 `<a>` | 保存到文件选择器 / 应用目录；保留服务端文件名 |
| 本地存储 | `client/storage.ts`（localStorage / sessionStorage + 内存兜底） | 偏好存储 + 安全存储分层；令牌不得写普通偏好 |
| Markdown | `react-markdown` + `remark-gfm` | 选择仍在维护的 Markdown 包；确认表格 / 代码块 / 链接 |
| 剪贴板 | `navigator.clipboard` | 平台剪贴板 API |
| 键盘与快捷键 | `hotkeys.ts` / `ShortcutsProvider` | 原生快捷键层；不要依赖 DOM |
| 响应式与主题 | AntD token + `--ws-*` + CSS | 需要把主题 token 抽成跨端共享值后再实现，避免视觉分叉 |

## 7. 契约变更规则

- 修改任务事件字段 / 终态语义 / 状态机：同步更新本文件、`docs/architecture.md`、
  `docs/changelog.md`；涉及公开接口时同步 `docs/api.md`。
- 修改 API 协议：按 `docs/standards.md` §8 同步 `AGENTS.md` §18、
  `docs/api.md`（对外部分）与本文件。
- 新增字段优先做成可选字段，旧客户端忽略未知字段、缺失字段按默认值处理；
  不假设事件一定按固定数量或固定顺序到达。
- 前端新增与平台无关的协议逻辑放在 `frontend/src/client/`（无 React / DOM），
  由 `frontend/src/client/*.test.ts` 覆盖；页面与 React 状态留在 `components/`、
  `state/`。
- Flutter 统一端的具体可行性、风险与迁移建议见
  [`docs/flutter-feasibility.md`](./flutter-feasibility.md)。
