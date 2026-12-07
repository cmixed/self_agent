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
