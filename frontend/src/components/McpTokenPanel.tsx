import { useCallback, useEffect, useState } from 'react'
import { PlusOutlined } from '@ant-design/icons'
import {
  Alert,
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
  message,
} from 'antd'

import { createMcpToken, listMcpTokens, revokeMcpToken } from '../services/auth'
import type { McpToken } from '../services/auth'
import EmptyState from './EmptyState'

const { Paragraph, Text } = Typography

const SCOPES = [
  { value: 'read', label: '只读（列成员 / 分组）' },
  { value: 'group:write', label: '分组管理（建组 / 拉人 / 改角色）' },
  { value: 'member:write', label: '成员导入（建账号 / 批量入组）' },
]

/**
 * MCP 令牌管理：签发专用令牌供外部 AI 客户端接入。
 * 与对外接口密钥分开——后者无 scope，前者默认只读、写权限需显式勾选。
 */
export default function McpTokenPanel() {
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
        供 Claude Desktop、Cursor 等外部 AI 客户端调用。令牌所属成员即身份，
        可见范围按该成员结算；scope 只决定能调用哪类工具，默认只读。 明文只在签发时显示一次。
      </Paragraph>
      <Alert
        type="info"
        showIcon
        message="客户端配置"
        description={
          <span>
            启动命令：<Text code>MCP_TOKEN=mcp-xxx uv run python -m app.mcp.server</Text>
            ，配置到客户端的 MCP servers 中（stdio）。
          </span>
        }
        style={{ marginBottom: 12 }}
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
        title="签发 MCP 令牌"
        open={creating}
        onCancel={() => setCreating(false)}
        onOk={() => void handleCreate()}
        confirmLoading={busy}
        okText="签发"
      >
        <Paragraph type="secondary">令牌只显示一次，请立即复制到客户端配置。</Paragraph>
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
            已复制
          </Button>
        }
      >
        <Paragraph type="secondary">请立即复制并保存到客户端配置，关闭后不再显示。</Paragraph>
        <Input.TextArea value={plainToken} readOnly autoSize={{ minRows: 2 }} />
      </Modal>
    </Card>
  )
}
