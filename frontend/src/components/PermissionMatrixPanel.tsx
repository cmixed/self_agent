import { App, Button, Checkbox, Empty, Select, Space, Table, Tag, Typography } from 'antd'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { createShare, getPermissionMatrix } from '../services/api'
import { listMembers } from '../services/auth'
import type { Member } from '../services/auth'
import type { PermissionMatrix } from '../types/api'

const { Text, Paragraph } = Typography

interface CapsDraft {
  search: boolean
  list: boolean
  read: boolean
  write: boolean
}

/** 权限矩阵：选一个成员，按「库 × 文档」逐行勾选能力，一次批量提交。 */
export default function PermissionMatrixPanel() {
  const { message } = App.useApp()
  const [members, setMembers] = useState<Member[]>([])
  const [subjectId, setSubjectId] = useState('')
  const [matrix, setMatrix] = useState<PermissionMatrix | null>(null)
  const [drafts, setDrafts] = useState<Record<string, CapsDraft>>({})
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  const loadMembers = useCallback(async () => {
    try {
      const rows = await listMembers()
      setMembers(rows)
      setSubjectId((current) => current || rows[0]?.user_id || '')
    } catch {
      setMembers([])
    }
  }, [])

  useEffect(() => {
    void loadMembers()
  }, [loadMembers])

  const loadMatrix = useCallback(async () => {
    if (!subjectId) {
      setMatrix(null)
      return
    }
    setLoading(true)
    try {
      const result = await getPermissionMatrix(subjectId)
      setMatrix(result)
      const initial: Record<string, CapsDraft> = {}
      for (const kb of result.items) {
        initial[`kb:${kb.kb_id}`] = { ...kb.caps }
        for (const doc of kb.documents) {
          initial[`doc:${doc.document_id}`] = { ...doc.caps }
        }
      }
      setDrafts(initial)
    } catch (err) {
      message.error(err instanceof Error ? err.message : '加载权限矩阵失败')
      setMatrix(null)
    } finally {
      setLoading(false)
    }
  }, [subjectId, message])

  useEffect(() => {
    void loadMatrix()
  }, [loadMatrix])

  const rows = useMemo(
    () =>
      (matrix?.items ?? []).flatMap((kb) => [
        { key: `kb:${kb.kb_id}`, kind: 'kb' as const, kbId: kb.kb_id, name: kb.kb_name, docId: '' },
        ...kb.documents.map((doc) => ({
          key: `doc:${doc.document_id}`,
          kind: 'doc' as const,
          kbId: kb.kb_id,
          name: doc.filename,
          docId: doc.document_id,
        })),
      ]),
    [matrix],
  )

  const dirtyKeys = useMemo(
    () =>
      rows
        .filter((row) => {
          const draft = drafts[row.key]
          if (!draft) return false
          const source =
            row.kind === 'kb'
              ? matrix?.items.find((kb) => kb.kb_id === row.kbId)?.caps
              : matrix?.items
                  .find((kb) => kb.kb_id === row.kbId)
                  ?.documents.find((doc) => doc.document_id === row.docId)?.caps
          return source
            ? draft.search !== source.search ||
                draft.list !== source.list ||
                draft.read !== source.read ||
                draft.write !== source.write
            : false
        })
        .map((row) => row.key),
    [rows, drafts, matrix],
  )

  const updateCaps = (key: string, cap: keyof CapsDraft, checked: boolean) => {
    setDrafts((prev) => {
      const current = prev[key] ?? { search: true, list: false, read: false, write: false }
      let next: CapsDraft = { ...current, [cap]: checked }
      if (next.write) next = { search: true, list: true, read: true, write: true }
      else if (next.read) next = { search: true, list: true, read: true, write: false }
      else if (next.list) next = { search: true, list: true, read: false, write: false }
      else next = { search: true, list: false, read: false, write: false }
      return { ...prev, [key]: next }
    })
  }

  const handleSave = async () => {
    if (!matrix || dirtyKeys.length === 0) {
      message.info('没有需要保存的变更')
      return
    }
    setSaving(true)
    let ok = 0
    let failed = 0
    for (const key of dirtyKeys) {
      const row = rows.find((item) => item.key === key)
      const caps = drafts[key]
      if (!row || !caps) continue
      try {
        await createShare(row.kbId, {
          subject_type: 'user',
          subject_id: matrix.subject_id,
          caps,
          document_ids: row.kind === 'doc' ? [row.docId] : [],
          reason: '权限矩阵批量配置',
        })
        ok += 1
      } catch {
        failed += 1
      }
    }
    setSaving(false)
    if (failed === 0) message.success(`已保存 ${ok} 项`)
    else message.warning(`${ok} 项成功，${failed} 项失败（可能是待审批冲突）`)
    await loadMatrix()
  }

  const columns = [
    {
      title: '知识库 / 文档',
      dataIndex: 'name',
      key: 'name',
      render: (_value: string, row: (typeof rows)[number]) =>
        row.kind === 'kb' ? (
          <Text strong>{row.name}</Text>
        ) : (
          <Text type="secondary">　└ {row.name}</Text>
        ),
    },
    ...(['search', 'list', 'read', 'write'] as const).map((cap) => ({
      title: { search: '检索', list: '列表', read: '原文', write: '编辑' }[cap],
      key: cap,
      width: 80,
      render: (_value: unknown, row: (typeof rows)[number]) => (
        <Checkbox
          checked={drafts[row.key]?.[cap] ?? false}
          disabled={cap === 'search'}
          onChange={(event) => updateCaps(row.key, cap, event.target.checked)}
        />
      ),
    })),
    {
      title: '当前',
      key: 'current',
      width: 120,
      render: (_value: unknown, row: (typeof rows)[number]) => {
        const caps = drafts[row.key]
        const label = caps?.write
          ? '可编辑'
          : caps?.read
            ? '只读'
            : caps?.list
              ? '可列表'
              : caps?.search
                ? '仅检索'
                : '无权限'
        return <Tag>{label}</Tag>
      },
    },
  ]

  return (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      <Space wrap>
        <Text strong>查看成员</Text>
        <Select
          value={subjectId || undefined}
          onChange={setSubjectId}
          style={{ width: 240 }}
          options={members.map((member) => ({ value: member.user_id, label: member.display_name }))}
          showSearch
          optionFilterProp="label"
        />
        <Button
          type="primary"
          loading={saving}
          disabled={dirtyKeys.length === 0}
          onClick={() => void handleSave()}
        >
          保存 {dirtyKeys.length > 0 ? `(${dirtyKeys.length})` : ''}
        </Button>
      </Space>
      <Paragraph type="secondary" style={{ margin: 0 }}>
        逐行勾选能力后一次提交。勾选会按「编辑 ⊃ 原文 ⊃ 列表 ⊃
        检索」自动补齐；管理员直接生效，普通成员提交的变更进入待审批。已通过分组获得的权限需到共享记录里撤销，这里只改直接授权。
      </Paragraph>
      {rows.length === 0 && !loading ? <Empty description="该成员暂无可见的知识库" /> : null}
      <Table
        size="small"
        loading={loading}
        dataSource={rows}
        columns={columns}
        pagination={false}
        rowKey="key"
        scroll={{ x: 'max-content' }}
      />
    </Space>
  )
}
