# 对外接口（/api/v1）

给「别的系统」用的最小闭环：提交任务 → 轮询状态 → 取回 Markdown。
与站内任务共用同一套编排、持久化与权限收敛，不是旁路。

## 1. 签发密钥

站内登录后，在「成员」页底部「对外接口密钥」里新建。**明文只显示一次**，关闭后无法再查看，丢了就吊销重签。

密钥权限 = 所属成员：能检索的文档、能用的模型、任务可见性，与该成员在站内完全一致。

## 2. 鉴权

所有 `/api/v1/*` 请求都带：

```
X-API-Key: kb-xxxxxxxxxxxxxxxx
```

无效、已吊销、成员被停用 → `401`。

## 3. 提交任务

```bash
curl -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H "X-API-Key: kb-xxxx" \
  -H "Content-Type: application/json" \
  -d '{"query": "根据知识库写一份 RAG 技术综述"}'
```

```json
{ "task_id": "8f2c…", "status": "running" }
```

可选字段：

| 字段 | 说明 |
|---|---|
| `depth` | 执行深度（与站内工作台一致） |
| `retrieval_mode` | `all` / `selected` / `none`；缺省按 `all`，**会收敛为「该成员可访问的文档集合」** |
| `scope` | `selected` 时的范围：`{"category_ids": [], "document_ids": []}` |

> 提交是异步的：接口立即返回，任务在后台跑（长文任务以分钟计）。

## 4. 轮询状态

```bash
curl http://127.0.0.1:8000/api/v1/tasks/8f2c… -H "X-API-Key: kb-xxxx"
```

```json
{
  "task_id": "8f2c…",
  "status": "completed",
  "error_type": null,
  "created_at": "2026-11-18T05:00:00+00:00",
  "finished_at": "2026-11-18T05:03:12+00:00",
  "has_result": true
}
```

`status` 取值：`running` / `completed` / `failed` / `cancelled`。
别人的任务一律 `404`（不暴露存在性），管理员也不例外。

## 5. 取回结果

```bash
curl http://127.0.0.1:8000/api/v1/tasks/8f2c…/result \
  -H "X-API-Key: kb-xxxx" -o result.md
```

- 成功：`200`，`text/markdown`，响应头 `X-Task-Status` 给出终态
- 未完成：`409`
- 无正文（失败或原文模式未产出）：`422`

## 6. 最小闭环示例（Python）

```python
import time, requests

BASE = "http://127.0.0.1:8000"
HEAD = {"X-API-Key": "kb-xxxx"}

task_id = requests.post(f"{BASE}/api/v1/tasks", headers=HEAD,
                        json={"query": "根据知识库写一份综述"}).json()["task_id"]

while True:
    state = requests.get(f"{BASE}/api/v1/tasks/{task_id}", headers=HEAD).json()
    if state["status"] != "running":
        break
    time.sleep(5)

if state["status"] == "completed":
    md = requests.get(f"{BASE}/api/v1/tasks/{task_id}/result", headers=HEAD).text
    open("result.md", "w", encoding="utf-8").write(md)
```

## 7. 权限边界（写论文时可以照这句）

> 对外接口不改变数据边界：检索范围在任务创建时按调用者的可见文档集合冻结，
> 越界文档在检索阶段就不存在，而不是生成后再过滤。

## 8. 尚未覆盖（如需再补）

- 任务取消接口（`POST /api/v1/tasks/{id}/cancel`）
- 结果同时返回引用来源清单（`sources`）
- 限流（当前依赖 API Key 吊销，未做 QPS 限制）

## 9. 资料集与权限矩阵（会话内接口）

以下接口走浏览器登录态，不属于 API Key 对外接口：

```text
GET    /api/collections                     资料集列表
POST   /api/collections                     建集（名称唯一）
PATCH  /api/collections/{id}                改名 / 说明
DELETE /api/collections/{id}                 删除（只清映射，库与共享保留）
POST   /api/collections/{id}/kbs             加库
DELETE /api/collections/{id}/kbs/{kb_id}     移出库
POST   /api/collections/{id}/grant           批量授权：展开成组内每库一条共享
GET    /api/access/matrix?subject_id=...     成员权限矩阵（管理员或本人）
```

资料集不参与权限结算，只把若干库聚合起来供批量授权；展开后的每条共享都是
普通 `kb_shares`，沿用审批流并可按库单独撤销。权限矩阵只反映当前可见范围，
写入仍通过 `create_share` 逐条提交。

## 10. MCP 外部客户端接入

外部 AI 客户端（Claude Desktop / Cursor）通过 stdio 启动 MCP Server，
环境变量 `MCP_TOKEN` 传入在「团队管理 → MCP 令牌」签发的专用令牌。

启动命令（在 backend 目录）：

```text
MCP_TOKEN=mcp-xxx uv run python -m app.mcp.server
```

令牌 scope：`read`（默认，只读）、`group:write`（分组管理）、
`member:write`（成员导入）。授予写权限时自动包含 `read`。
令牌所属成员即身份，可见范围照旧按成员结算。

管理工具（浏览器登录态）：

```text
GET    /api/mcp-tokens
POST   /api/mcp-tokens
DELETE /api/mcp-tokens/{id}
```

MCP 工具：whoami / list_groups / get_group / get_member / list_members /
get_group_members / create_group / update_group / add_group_member /
remove_group_member / set_group_role / preview_import_members /
confirm_import_members。

建议调用顺序：whoami 确认身份与 scope → list_* 了解现状 → 写操作；
成员导入先 preview 再 confirm。

成员导入必须两步：先 preview 得到 token 与计划，确认后 confirm 才写入。

## 11. 团队操作提案（AI 助理）

面向界面内的「一句话改团队」：AI 只产出计划，人批准后才执行。

```text
POST /api/team/assistant/plan                     {instruction, dry_run?}
GET  /api/team/assistant/proposals?limit=20
GET  /api/team/assistant/proposals/{id}
POST /api/team/assistant/proposals/{id}/confirm   {approved_op_ids?, note?}
POST /api/team/assistant/proposals/{id}/reject    {note?}
```

### 出方案

```json
{ "instruction": "把何川加进工程组，角色设为编辑者" }
```

返回一份**待审批**方案，**不执行任何操作**：

```json
{
  "proposal_id": "prop-1a2b3c4d5e6f",
  "status": "pending",
  "summary": "将何川加入工程组，并设置组内角色为编辑者",
  "executable_count": 2,
  "expires_at": "2026-12-08T03:30:00+00:00",
  "ops": [
    {
      "op_id": "op-1",
      "kind": "add_group_member",
      "summary": "把何川加入工程组",
      "target": "工程组 / 何川",
      "diff": [
        { "field": "状态", "before": "不在组内", "after": "在组内" },
        { "field": "角色", "before": "—", "after": "组内成员" }
      ],
      "valid": true,
      "error": null,
      "risk": "normal"
    }
  ]
}
```

`valid=false` 的条目保留在方案里并带 `error`（如「找不到名为「X」的分组」
「该分组只剩这一位编辑者」），审批人能看到**为什么做不了**，而不是条目凭空消失。
`risk=elevated` 标记移除成员、降级角色这类需要多看一眼的操作。

`dry_run=true` 时不落库，只回方案供试看。

### 审批执行

`approved_op_ids` 省略 = 批准全部可执行项；传 `[]` = 整体驳回。

```json
{ "approved_op_ids": ["op-1"], "note": "先加一个人看看" }
```

返回 `status` 为 `applied`（全成功）/ `partial`（有失败）/ `rejected`，
`results[]` 逐条给出 `applied` / `failed` / `skipped` 与原因。执行是**逐条**的：
单条失败不回滚已成功项，也不中断后续条目。

### 约束

- 同一提案只能确认一次：第二次返回 409。
- 提案 30 分钟过期，过期后 409，必须重新生成。
- 只有提案生成者（或系统管理员）能确认 / 驳回，其余成员 403。
- 删除成员、删知识库、删资料集、改密码、签发密钥：指令入口直接 422。
- 执行时权限仍由 `access.py` 结算；AI 不会绕过权限引擎。

## 12. 团队待办汇总

侧栏与顶栏切换器上的橙色徽标用这一个只读接口，不随页面挂载：

```http
GET /api/team/pending-summary
Authorization: Bearer <token>
```

```json
{ "pending_shares": 2, "pending_group_members": 1 }
```

计数口径与「点进去看到的条数」一致：待审批共享走 `all_shares`（管理员看全部，
成员退化为「与我相关」）；待入组只统计 `can_manage` 的分组——申请人自己不计入
自己的待办。普通成员调用也返回 200，但计数只会是自己能处理的那部分。

## 13. 账号注册、找回密码与邮箱验证码登录

登录页未登录即可调用，均不要求 Bearer 令牌：

```text
GET  /api/auth/config                认证能力开关
                                     （注册 / 找回密码 / 邮箱验证码是否可用、密码最小长度）
POST /api/auth/register              开放注册 {username, display_name?, email?, password}
POST /api/auth/reset/request         发送找回验证码 {account}
POST /api/auth/reset/confirm         验证码重置 {account, code, new_password}
POST /api/auth/email-login/hint      公开：按用户名查预留邮箱线索 {account} → {email_hint: "a***e@example.com" | null}
POST /api/auth/email-login/request   发送登录验证码 {email, account?}（与账号的预留邮箱一致才发码）
POST /api/auth/email-login/confirm   邮箱验证码登录 {email, code} → {token, expires_at, user}
```

- `config.email_code_enabled` 与 `password_reset_enabled` 同源（都看 SMTP 是否配置）；
  配置后前端才展示「验证码登录」入口并能发送绑定邮箱验证码。
- `register` 成功返回与登录相同的 `{token, expires_at, user}`，新账号固定为
  `member` / `active`；`AUTH_ALLOW_REGISTRATION=false` 时返回 403。
- 三种验证码（找回密码 / 验证码登录 / 绑定邮箱）各自独立：同一账号每个用途各留
  一条码、各自冷却（默认 60 秒），发新码作废旧码；6 位数字、10 分钟有效、
  连续错 5 次作废。摘要绑定用途，找回密码的码不能用来登录。
- `email-login/hint` 是登录页的「预留邮箱」提示来源：请求体 `{account}`（用户名或
  邮箱，未登录可读），返回该账号预留邮箱的掩码（前后几位 + `*` + 域名），**不含完整
  地址**；账号不存在 / 停用 / 未绑定邮箱统一返回 `{email_hint: null}`，不区分原因。
  前端先让用户填用户名，再据此提示预留邮箱前后几位，用户补全完整邮箱后走下一接口。
- `email-login/request` 是「输完整邮箱、匹配一致才发码」：请求体 `{email}` 或
  `{email, account}`；带 `account` 时按该账号的预留邮箱比对，不带时（旧客户端）
  按邮箱精确匹配任意已绑定且可用的账号；完全一致（忽略大小写）才发码，返回
  `sent=true` 与脱敏的 `email_hint`；不一致 / 未绑定 / 账号停用统一返回
  `sent=false`、`email_hint=null`、
  `message="邮箱与预留邮箱不一致，验证码未发送"`，不占冷却也不回显任何残留掩码。
  冷却期内同样 `sent=false`，带 `retry_after`，不重发。
- `reset/request` 不区分「账号不存在」与「未绑定邮箱」，统一返回 `sent=false`
  与通用提示（防枚举）。
- `email_hint` / 邮件日志统一使用同一套掩码规则（前后各留几位、中间打码、域名保留）：
  本地部分 ≤ 2 位留首字符（`ab@x.com` → `a***@x.com`），3–5 位留首尾各 1 位
  （`alice@x.com` → `a***e@x.com`），≥ 6 位留前 2 与末 2 位
  （`reader@x.com` → `re***er@x.com`）。
- `email-login/confirm` 验证通过后签发与密码登录相同的令牌；账号被停用返回 403，
  验证码不存在 / 已用 / 过期 / 错误均返回 400。
- 未绑定邮箱或 `SMTP` 未配置时无法自助找回或验证码登录，由管理员在「成员」页重置密码。

## 14. 绑定 / 修改邮箱（会话内接口）

需要登录（`Authorization: Bearer`）；验证码发往**新邮箱**：

```text
POST /api/auth/email/request   {email, current_password}
    → {sent, email_hint, message, retry_after}
POST /api/auth/email/confirm   {email, code} → MemberOut
```

- `email/request` 先验证当前密码（错误 400 `当前密码不正确`）；新邮箱为空 / 格式错
  400、与当前邮箱相同 400、被他人占用 409；验证码只对发出时填的邮箱生效。
- `email/confirm` 要求 `email` 与发码时一致（不一致 400），验证码一次性；确认时
  会再次检查占用（发码后被别人绑走 → 409），成功后立即生效：可用新邮箱验证码 /
  密码登录，旧邮箱不再对应本账号。
- 两种接口在 SMTP 未配置时返回 503（`email_not_configured`）；发送失败清掉刚写入的码。

