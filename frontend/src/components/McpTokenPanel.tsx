import { PlusOutlined } from '@ant-design/icons'
import {
  App,
  Button,
  Card,
  Checkbox,
  Input,
  Modal,
  Popconfirm,
  Space,
  Table,
  Tag,
  Typography,
} from 'antd'
import { useCallback, useEffect, useState } from 'react'

import { createMcpToken, listMcpTokens, revokeMcpToken } from '../services/auth'
import type { McpToken } from '../services/auth'

import ConfigSample from './ConfigSample'
import EmptyState from './EmptyState'

const { Paragraph } = Typography

const SCOPES = [
  { value: 'read', label: '只读（列成员 / 分组）' },
  { value: 'group:write', label: '分组管理（建组 / 拉人 / 改角色）' },
  { value: 'member:write', label: '成员导入（建账号 / 批量入组）' },
]

const CONFIG_JSON = [
  '{',
  '  "mcpServers": {',
  '    "self-agent-team": {',
  '      "command": "uv",',
  '      "args": ["run", "python", "-m", "app.mcp.server"],',
  '      "cwd": "/绝对路径/team-kb-agent/backend",',
  '      "env": { "MCP_TOKEN": "mcp-你的令牌" }',
  '    }',
  '  }',
  '}',
].join('\n')

/**
 * MCP 令牌管理：签发专用令牌供外部 AI 客户端接入。
 *
 * 与对外接口密钥的分工见 `docs/design.md`：密钥走 HTTP 提交任务并取回文档，
 * 令牌走 MCP 协议改组织结构，所以这里多一层 scope（默认只读）。
 * 视觉与交互与密钥面板保持一致：说明 → 配置示例 → 列表 → 签发。
 */
export default function McpTokenPanel() {
  const { message } = App.useApp()
  const [tokens, setTokens] = useState<McpToken[]>([])
  const [loading, setLoading] = useState(false)
  const [creating, setCreating] = useState(false)
  const [label, setLabel] = useState('')
  const [scopes, setScopes] = useState<string[]>(['read'])
  const [plainToken, setPlainToken] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setTokens(await listMcpTokens())
    } catch {
      setTokens([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async () => {
    setBusy(true)
    try {
      const created = await createMcpToken(label.trim(), scopes)
      setPlainToken(created.token)
      setCreating(false)
      setLabel('')
      setScopes(['read'])
      await load()
    } catch (err) {
      message.error(err instanceof Error ? err.message : '签发失败')
    } finally {
      setBusy(false)
    }
  }

  const handleRevoke = async (token: McpToken) => {
    try {
      await revokeMcpToken(token.token_id)
      message.success('令牌已吊销')
      await load()
    } catch (err) {
      message.error(err instanceof Error ? err.message : '吊销失败')
    }
  }

  return (
    <Card
      variant="borderless"
      title="MCP 令牌"
      extra={
        <Button icon={<PlusOutlined />} onClick={() => setCreating(true)}>
          签发令牌
        </Button>
      }
    >
      <Paragraph type="secondary" style={{ marginBottom: 12 }}>
        让 Claude Desktop、Cursor 等外部 AI 客户端管理团队。令牌身份等于签发成员， scope
        只决定能调哪类工具，默认只读；明文只显示一次。
      </Paragraph>
      <ConfigSample
        hint="填进客户端的 MCP servers（stdio）。cwd 必须是 backend 目录，否则找不到 app 包。"
        rows={[{ label: '客户端配置', value: CONFIG_JSON }]}
      />
      <Table<McpToken>
        rowKey="token_id"
        size="small"
        loading={loading}
        pagination={false}
        dataSource={tokens}
        scroll={{ x: 'max-content' }}
        locale={{
          emptyText: <EmptyState title="还没有 MCP 令牌" hint="签发一个，供外部 AI 客户端使用" />,
        }}
        columns={[
          { title: '名称', dataIndex: 'label', render: (value: string) => value || '未命名' },
          {
            title: '权限',
            dataIndex: 'scopes',
            width: 240,
            render: (values: string[]) => (
              <Space size={4} wrap>
                {values.map((scope) => (
                  <Tag key={scope} color={scope === 'read' ? 'default' : 'blue'}>
                    {scope}
                  </Tag>
                ))}
              </Space>
            ),
          },
          {
            title: '状态',
            dataIndex: 'revoked_at',
            width: 100,
            render: (value: string | null) => (
              <Tag color={value ? 'default' : 'green'}>{value ? '已吊销' : '有效'}</Tag>
            ),
          },
          {
            title: '创建时间',
            dataIndex: 'created_at',
            width: 170,
            render: (value: string) => value.slice(0, 16).replace('T', ' '),
          },
          {
            title: '最近调用',
            dataIndex: 'last_used_at',
            width: 170,
            render: (value: string | null) =>
              value ? value.slice(0, 16).replace('T', ' ') : '从未',
          },
          {
            title: '操作',
            key: 'actions',
            width: 90,
            render: (_value, record) =>
              record.revoked_at ? null : (
                <Popconfirm
                  title="吊销后该令牌立即失效"
                  onConfirm={() => void handleRevoke(record)}
                >
                  <Button type="link" danger size="small">
                    吊销
                  </Button>
                </Popconfirm>
              ),
          },
        ]}
      />

      <Modal
        title="签发令牌"
        open={creating}
        onCancel={() => setCreating(false)}
        onOk={() => void handleCreate()}
        confirmLoading={busy}
        okText="签发"
      >
        <Paragraph type="secondary">令牌只显示一次，签发后请立即复制到客户端配置。</Paragraph>
        <Input
          placeholder="名称（如 Claude Desktop）"
          value={label}
          onChange={(event) => setLabel(event.target.value)}
          maxLength={60}
        />
        <div style={{ marginTop: 12 }}>
          <Checkbox.Group
            options={SCOPES}
            value={scopes}
            onChange={(values) => setScopes(values as string[])}
          />
        </div>
        <Paragraph type="secondary" style={{ margin: '8px 0 0' }}>
          授予写权限时自动包含只读；成员导入仅管理员可用。
        </Paragraph>
      </Modal>

      <Modal
        title="令牌已签发"
        open={Boolean(plainToken)}
        onCancel={() => setPlainToken('')}
        footer={
          <Button type="primary" onClick={() => setPlainToken('')}>
            我已保存
          </Button>
        }
      >
        <Paragraph type="warning">此行只显示一次，关闭后无法再次查看；请立即复制保存。</Paragraph>
        <Paragraph code copyable={{ text: plainToken }}>
          {plainToken}
        </Paragraph>
      </Modal>
    </Card>
  )
}
