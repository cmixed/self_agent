import { App, Button, Card, Checkbox, Empty, Input, Select, Space, Tag, Typography } from 'antd'
import { useCallback, useEffect, useState } from 'react'

import type { CollectionItem, DocumentCaps, GroupItem, KnowledgeBase } from '../types/api'
import {
  addCollectionKb,
  createCollection,
  deleteCollection,
  grantCollection,
  listCollections,
  removeCollectionKb,
  updateCollection,
} from '../services/api'
import type { Member } from '../services/auth'

const { Text, Paragraph } = Typography

const DEFAULT_CAPS: DocumentCaps = { search: true, list: false, read: false, write: false }

interface CollectionPanelProps {
  kbs: KnowledgeBase[]
  groups: GroupItem[]
  members: Member[]
}

/** 资料集：把若干知识库聚合起来，一次授权展开成组内各库的普通共享。 */
export default function CollectionPanel({ kbs, groups, members }: CollectionPanelProps) {
  const { message, modal } = App.useApp()
  const [items, setItems] = useState<CollectionItem[]>([])
  const [loading, setLoading] = useState(true)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const result = await listCollections()
      setItems(result.items)
    } catch (err) {
      message.error(err instanceof Error ? err.message : '加载资料集失败')
    } finally {
      setLoading(false)
    }
  }, [message])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async () => {
    if (!name.trim()) {
      message.warning('请填写资料集名称')
      return
    }
    setSaving(true)
    try {
      await createCollection({ name: name.trim(), description: description.trim() })
      setName('')
      setDescription('')
      message.success('资料集已创建')
      await load()
    } catch (err) {
      message.error(err instanceof Error ? err.message : '创建失败')
    } finally {
      setSaving(false)
    }
  }

  const handleRename = (item: CollectionItem) => {
    let nextName = item.name
    let nextDesc = item.description
    modal.confirm({
      title: '编辑资料集',
      content: (
        <Space direction="vertical" style={{ width: '100%' }}>
          <Input defaultValue={item.name} onChange={(e) => (nextName = e.target.value)} />
          <Input.TextArea
            defaultValue={item.description}
            onChange={(e) => (nextDesc = e.target.value)}
            rows={2}
          />
        </Space>
      ),
      onOk: async () => {
        await updateCollection(item.collection_id, {
          name: nextName.trim(),
          description: nextDesc.trim(),
        })
        message.success('已更新')
        await load()
      },
    })
  }

  const handleAddKb = (item: CollectionItem) => {
    const available = kbs.filter((kb) => !item.kb_ids.includes(kb.kb_id))
    if (available.length === 0) {
      message.info('所有知识库都已在资料集中')
      return
    }
    let kbId = available[0].kb_id
    modal.confirm({
      title: `向「${item.name}」添加知识库`,
      content: (
        <Select
          defaultValue={kbId}
          style={{ width: '100%' }}
          onChange={(value) => (kbId = value)}
          options={available.map((kb) => ({ value: kb.kb_id, label: kb.name }))}
        />
      ),
      onOk: async () => {
        await addCollectionKb(item.collection_id, kbId)
        message.success('已加入资料集')
        await load()
      },
    })
  }

  const handleGrant = (item: CollectionItem) => {
    const form: {
      subjectType: 'group' | 'user' | 'team'
      subjectId: string
      caps: DocumentCaps
      reason: string
    } = { subjectType: 'group', subjectId: '', caps: { ...DEFAULT_CAPS }, reason: '' }
    const subjectOptions =
      form.subjectType === 'group'
        ? groups.map((group) => ({ value: group.group_id, label: group.name }))
        : members.map((member) => ({ value: member.user_id, label: member.display_name }))

    modal.confirm({
      title: `批量授权「${item.name}」`,
      width: 520,
      content: (
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Paragraph type="secondary" style={{ margin: 0 }}>
            将对资料集内每个知识库各生成一条共享记录；可随时在知识库页单独撤销。
          </Paragraph>
          <Select
            defaultValue="group"
            style={{ width: '100%' }}
            onChange={(value) => {
              form.subjectType = value as 'group' | 'user' | 'team'
              form.subjectId = ''
            }}
            options={[
              { value: 'group', label: '分组（一批人）' },
              { value: 'user', label: '单个成员' },
              { value: 'team', label: '全团队' },
            ]}
          />
          {form.subjectType !== 'team' ? (
            <Select
              style={{ width: '100%' }}
              placeholder={form.subjectType === 'group' ? '选择分组' : '选择成员'}
              value={form.subjectId || undefined}
              onChange={(value) => (form.subjectId = value)}
              options={subjectOptions}
              showSearch
              optionFilterProp="label"
            />
          ) : null}
          <Space size={16} wrap>
            <Checkbox checked disabled>
              可被检索
            </Checkbox>
            <Checkbox
              checked={form.caps.list}
              onChange={(e) => {
                form.caps = {
                  search: true,
                  list: e.target.checked,
                  read: e.target.checked ? form.caps.read : false,
                  write: e.target.checked ? form.caps.write : false,
                }
              }}
            >
              可看文件列表
            </Checkbox>
            <Checkbox
              checked={form.caps.read}
              onChange={(e) => {
                form.caps = {
                  search: true,
                  list: e.target.checked ? true : form.caps.list,
                  read: e.target.checked,
                  write: e.target.checked ? form.caps.write : false,
                }
              }}
            >
              可看原文
            </Checkbox>
            <Checkbox
              checked={form.caps.write}
              onChange={(e) => {
                form.caps = {
                  search: true,
                  list: e.target.checked ? true : form.caps.list,
                  read: e.target.checked ? true : form.caps.read,
                  write: e.target.checked,
                }
              }}
            >
              可编辑
            </Checkbox>
          </Space>
          <Input.TextArea
            placeholder="说明（可选）"
            rows={2}
            onChange={(e) => (form.reason = e.target.value)}
          />
        </Space>
      ),
      onOk: async () => {
        if (form.subjectType !== 'team' && !form.subjectId) {
          message.warning('请选择授权对象')
          return
        }
        const result = await grantCollection(item.collection_id, {
          subject_type: form.subjectType,
          subject_id: form.subjectType === 'team' ? '*' : form.subjectId,
          caps: form.caps,
          reason: form.reason,
        })
        const failed = result.items.filter((entry) => entry.error)
        if (failed.length === 0) {
          message.success(`已对 ${result.items.length} 个知识库授权`)
        } else {
          message.warning(`${result.items.length - failed.length} 成功，${failed.length} 失败`)
        }
        await load()
      },
    })
  }

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card size="small" title="新建资料集">
        <Space wrap>
          <Input
            placeholder="资料集名称"
            value={name}
            onChange={(e) => setName(e.target.value)}
            style={{ width: 240 }}
          />
          <Input
            placeholder="说明（可选）"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            style={{ width: 320 }}
          />
          <Button type="primary" loading={saving} onClick={() => void handleCreate()}>
            创建
          </Button>
        </Space>
        <Paragraph type="secondary" style={{ margin: '8px 0 0' }}>
          资料集只把几个知识库组织在一起，方便一次授权；权限仍按库（或库内文件）单独结算，撤销也在知识库页进行。
        </Paragraph>
      </Card>

      {items.length === 0 && !loading ? (
        <Empty description="还没有资料集，先在上方创建一个" />
      ) : null}

      {items.map((item) => (
        <Card
          key={item.collection_id}
          size="small"
          title={item.name}
          extra={
            <Space size={4}>
              <Button type="link" size="small" onClick={() => handleAddKb(item)}>
                加库
              </Button>
              <Button type="link" size="small" onClick={() => handleGrant(item)}>
                批量授权
              </Button>
              {item.can_manage ? (
                <>
                  <Button type="link" size="small" onClick={() => handleRename(item)}>
                    编辑
                  </Button>
                  <Button
                    type="link"
                    size="small"
                    danger
                    onClick={() => {
                      modal.confirm({
                        title: `删除「${item.name}」？`,
                        content: '只删除资料集本身，知识库和已生成的共享不受影响。',
                        onOk: async () => {
                          await deleteCollection(item.collection_id)
                          message.success('已删除')
                          await load()
                        },
                      })
                    }}
                  >
                    删除
                  </Button>
                </>
              ) : null}
            </Space>
          }
        >
          <Paragraph type="secondary" style={{ marginTop: 0 }}>
            {item.description || '暂无说明'}
          </Paragraph>
          {item.kb_count === 0 ? (
            <Text type="secondary">还没有加入知识库</Text>
          ) : (
            <Space size={6} wrap>
              {item.kb_ids.map((kbId) => {
                const kb = kbs.find((entry) => entry.kb_id === kbId)
                return (
                  <Tag
                    key={kbId}
                    closable={item.can_manage}
                    onClose={async () => {
                      await removeCollectionKb(item.collection_id, kbId)
                      await load()
                    }}
                  >
                    {kb?.name ?? kbId}
                  </Tag>
                )
              })}
            </Space>
          )}
        </Card>
      ))}
    </Space>
  )
}
