"""MCP 接入：外部 AI 客户端管理成员与分组。

只做薄封装，全部业务逻辑复用既有 service；权限判定由
``McpIdentity``（成员身份 + scope）与 service 内的 ``user`` 参数完成。
"""
