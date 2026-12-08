import { PlusOutlined } from '@ant-design/icons'
import { App, Button, Card, Input, Modal, Popconfirm, Table, Tag, Typography } from 'antd'
import { useState } from 'react'

import { createApiKey, revokeApiKey } from '../services/auth'
import type { ApiKey } from '../services/auth'

import EmptyState from './EmptyState'
import ConfigSample from './ConfigSample'

interface KeysPanelProps {
  keys: ApiKey[]
  loading: boolean
  /** 新增或吊销后由页面重拉清单（列表与「接口密钥（N）」计数共用同一份数据） */
  onChange: () => void | Promise<void>
}

const { Paragraph } = Typography

/**
 * 对外接口密钥：其他系统用 X-API-Key 调 /api/v1/tasks。
 *
 * 密钥权限与签发成员一致、检索范围按该成员的能力集合判定，明文只显示一次，
 * 所以「创建成功」这一屏是唯一一次看到它的机会——关闭即不可再取。
 */
export default function KeysPanel({ keys, loading, onChange }: KeysPanelProps) {
  const { message } = App.useApp()
  const [creating, setCreating] = useState(false)
  const [newLabel, setNewLabel] = useState('')
  const [plainKey, setPlainKey] = useState('')

  const handleCreate = async () => {
    try {
      const created = await createApiKey(newLabel.trim())
      setPlainKey(created.key)
      setCreating(false)
      setNewLabel('')
      await onChange()
    } catch (err) {
      message.error(err instanceof Error ? err.message : '创建密钥失败')
    }
  }

  const handleRevoke = async (key: ApiKey) => {
    try {
      await revokeApiKey(key.key_id)
      message.success('密钥已吊销')
      await onChange()
    } catch (err) {
      message.error(err instanceof Error ? err.message : '吊销失败')
    }
  }

  return (
    <>
      <Card
        variant="borderless"
        title="对外接口密钥"
        extra={
          <Button icon={<PlusOutlined />} onClick={() => setCreating(true)}>
            签发密钥
          </Button>
        }
      >
        <Paragraph type="secondary" style={{ marginBottom: 12 }}>
          让业务系统把任务丢进来并取走 Markdown。密钥身份等于签发成员，检索范围按该成员
          的能力集合判定；明文只显示一次。
        </Paragraph>
        <ConfigSample
          hint="密钥放在 X-API-Key 头里；提交后拿到 task_id，再轮询状态、取回正文。"
          rows={[
            {
              label: '提交任务',
              value: [
                'curl -X POST http://127.0.0.1:8000/api/v1/tasks \\',
                '  -H "X-API-Key: kb-你的密钥" \\',
                '  -H "Content-Type: application/json" \\',
                '  -d \'{"query": "根据知识库写一份 RAG 综述"}\'',
              ].join('\n'),
            },
            {
              label: '取回正文',
              value: 'GET /api/v1/tasks/{task_id}/result',
            },
          ]}
        />
        <Table<ApiKey>
          rowKey="key_id"
          size="small"
          loading={loading}
          pagination={false}
          dataSource={keys}
          scroll={{ x: 'max-content' }}
          locale={{
            emptyText: <EmptyState title="还没有密钥" hint="新建一个，用于外部系统对接" />,
          }}
          columns={[
            { title: '名称', dataIndex: 'label', render: (value: string) => value || '未命名' },
            {
              title: '状态',
              dataIndex: 'revoked_at',
              width: 110,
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
                    title="吊销后该密钥立即失效"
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
      </Card>

      <Modal
        title="签发密钥"
        open={creating}
        onCancel={() => setCreating(false)}
        onOk={() => void handleCreate()}
        okText="签发"
        destroyOnHidden
      >
        <Paragraph type="secondary">密钥只显示一次，签发后请立即复制到调用方配置。</Paragraph>
        <Input
          placeholder="用途备注，例如：Jenkins 夜间报告"
          value={newLabel}
          onChange={(event) => setNewLabel(event.target.value)}
        />
      </Modal>

      <Modal
        title="密钥已签发"
        open={Boolean(plainKey)}
        onCancel={() => setPlainKey('')}
        footer={
          <Button type="primary" onClick={() => setPlainKey('')}>
            我已保存
          </Button>
        }
      >
        <Paragraph type="warning">此行只显示一次，关闭后无法再次查看；请立即复制保存。</Paragraph>
        <Paragraph code copyable={{ text: plainKey }}>
          {plainKey}
        </Paragraph>
      </Modal>
    </>
  )
}
