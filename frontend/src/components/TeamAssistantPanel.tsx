import { useMemo, useState } from 'react'
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  MinusCircleOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { App, Button, Card, Checkbox, Empty, Input, Popconfirm, Space, Tag, Typography } from 'antd'

import { confirmTeamProposal, planTeamOps, rejectTeamProposal } from '../services/api'
import type { ProposalOp, ProposalResult, ProposalStatus, TeamProposal } from '../types/api'

const { Text, Paragraph } = Typography

const KIND_LABEL: Record<string, string> = {
  create_group: '新建分组',
  add_group_member: '加入分组',
  set_group_role: '调整角色',
  remove_group_member: '移出分组',
  share_kb: '授权知识库',
  create_collection: '新建资料集',
}

const STATUS_META: Record<ProposalStatus, { label: string; color: string }> = {
  pending: { label: '待审批', color: 'orange' },
  applied: { label: '已执行', color: 'green' },
  partial: { label: '部分成功', color: 'gold' },
  rejected: { label: '已驳回', color: 'default' },
  expired: { label: '已过期', color: 'default' },
}

const EXAMPLES = [
  '新建「视觉组」，把张三、李四加进去，两人都是编辑者',
  '把「RAG 综述」这个库授权给视觉组，只给检索和阅读',
  '新建资料集「核心文献」，收录 RAG 综述和检索增强两个库',
]

/**
 * 团队操作提案台：一句话 → AI 出方案 → 逐条勾选 → 执行。
 *
 * 关键约束：生成方案不写任何业务数据；执行必须经过这里的勾选。
 * AI 只负责翻译意图与解释影响，能不能落地由后端按真实权限裁决，
 * 所以「不可执行」的条目会带原因显示，而不是静默消失。
 */
export default function TeamAssistantPanel() {
  const { message } = App.useApp()
  const [instruction, setInstruction] = useState('')
  const [proposal, setProposal] = useState<TeamProposal | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [planning, setPlanning] = useState(false)
  const [busy, setBusy] = useState(false)

  const pending = proposal?.status === 'pending'
  const executable = useMemo(
    () => (proposal?.ops ?? []).filter((op) => op.valid).map((op) => op.op_id),
    [proposal],
  )

  const toggle = (opId: string, checked: boolean) => {
    setSelected((current) =>
      checked ? [...current, opId] : current.filter((item) => item !== opId),
    )
  }

  const handlePlan = async () => {
    const text = instruction.trim()
    if (!text) {
      message.warning('先写一句要做的团队变更')
      return
    }
    setPlanning(true)
    try {
      const result = await planTeamOps(text)
      setProposal(result)
      setSelected(result.ops.filter((op) => op.valid).map((op) => op.op_id))
    } catch (err) {
      message.error(err instanceof Error ? err.message : '生成方案失败')
    } finally {
      setPlanning(false)
    }
  }

  const handleConfirm = async () => {
    if (!proposal) return
    if (selected.length === 0) {
      message.warning('没有勾选任何操作')
      return
    }
    setBusy(true)
    try {
      const updated = await confirmTeamProposal(proposal.proposal_id, selected)
      setProposal(updated)
      setSelected([])
      if (updated.status === 'applied') {
        message.success('已按方案执行')
      } else {
        message.warning('部分操作没有成功，请看下方逐条结果')
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '执行失败')
    } finally {
      setBusy(false)
    }
  }

  const handleReject = async () => {
    if (!proposal) return
    setBusy(true)
    try {
      const updated = await rejectTeamProposal(proposal.proposal_id, '审批人驳回')
      setProposal(updated)
      setSelected([])
      message.info('已驳回，没有改动任何数据')
    } catch (err) {
      message.error(err instanceof Error ? err.message : '驳回失败')
    } finally {
      setBusy(false)
    }
  }

  const handleReset = () => {
    setProposal(null)
    setSelected([])
    setInstruction('')
  }

  const statusMeta = proposal ? STATUS_META[proposal.status] : null

  return (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <Card size="small">
        <Space direction="vertical" size="small" style={{ width: '100%' }}>
          <Text type="secondary">
            用一句话描述要做的团队变更。系统会先生成方案，逐条确认后才执行——
            生成方案这一步不会改动任何数据。
          </Text>
          <Input.TextArea
            value={instruction}
            onChange={(event) => setInstruction(event.target.value)}
            placeholder="例如：把张三加进视觉组，角色设为编辑者"
            autoSize={{ minRows: 3, maxRows: 6 }}
            maxLength={500}
            showCount
          />
          <Space size={4} wrap>
            <Text type="secondary">试试：</Text>
            {EXAMPLES.map((sample) => (
              <Button key={sample} size="small" type="text" onClick={() => setInstruction(sample)}>
                {sample.length > 22 ? `${sample.slice(0, 22)}…` : sample}
              </Button>
            ))}
          </Space>
          <Space>
            <Button
              type="primary"
              icon={<ThunderboltOutlined />}
              loading={planning}
              onClick={() => void handlePlan()}
            >
              生成方案
            </Button>
            {proposal ? (
              <Button type="text" onClick={handleReset}>
                清空
              </Button>
            ) : null}
          </Space>
        </Space>
      </Card>

      {proposal === null ? (
        <Empty
          description="还没有方案。输入指令后生成，确认之前系统不会改动任何数据。"
          image={Empty.PRESENTED_IMAGE_SIMPLE}
        />
      ) : (
        <Card
          size="small"
          title={
            <Space size={6} wrap>
              <span>执行方案</span>
              {statusMeta ? <Tag color={statusMeta.color}>{statusMeta.label}</Tag> : null}
              <Text type="secondary">
                {proposal.executable_count}/{proposal.ops.length} 项可执行
              </Text>
            </Space>
          }
        >
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            {proposal.summary ? <Paragraph>{proposal.summary}</Paragraph> : null}

            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              {proposal.ops.map((op) => (
                <OpRow
                  key={op.op_id}
                  op={op}
                  checked={selected.includes(op.op_id)}
                  disabled={!pending}
                  onToggle={(next) => toggle(op.op_id, next)}
                />
              ))}
            </Space>

            {pending ? (
              <Space wrap>
                <Button type="primary" loading={busy} onClick={() => void handleConfirm()}>
                  执行选中（{selected.length}）
                </Button>
                <Popconfirm
                  title="驳回这份方案？"
                  description="驳回后不会执行任何操作。"
                  okText="驳回"
                  cancelText="取消"
                  onConfirm={() => void handleReject()}
                >
                  <Button loading={busy}>全部驳回</Button>
                </Popconfirm>
                <Button type="text" onClick={() => setSelected(executable)}>
                  全选可执行
                </Button>
                <Button type="text" onClick={() => setSelected([])}>
                  清空勾选
                </Button>
              </Space>
            ) : null}

            {proposal.results && proposal.results.length > 0 ? (
              <Space direction="vertical" size={6} style={{ width: '100%' }}>
                <Text strong>执行结果</Text>
                {proposal.results.map((item) => (
                  <ResultRow key={item.op_id} item={item} />
                ))}
              </Space>
            ) : null}
          </Space>
        </Card>
      )}
    </Space>
  )
}

function OpRow({
  op,
  checked,
  disabled,
  onToggle,
}: {
  op: ProposalOp
  checked: boolean
  disabled: boolean
  onToggle: (checked: boolean) => void
}) {
  return (
    <div className={`op-row${op.valid ? '' : ' is-blocked'}`}>
      <Checkbox
        checked={checked}
        disabled={disabled || !op.valid}
        onChange={(event) => onToggle(event.target.checked)}
      />
      <div className="op-row__body">
        <Space size={6} wrap>
          <Tag>{KIND_LABEL[op.kind] ?? op.kind}</Tag>
          {op.risk === 'elevated' ? <Tag color="orange">需谨慎</Tag> : null}
          {op.valid ? null : <Tag color="red">不可执行</Tag>}
        </Space>
        <Text strong>{op.summary || op.target}</Text>
        {op.diff.length > 0 ? (
          <div className="op-row__diff">
            {op.diff.map((item) => (
              <Text key={`${op.op_id}-${item.field}`} type="secondary">
                {item.field}：{item.before || '—'} → {item.after}
              </Text>
            ))}
          </div>
        ) : null}
        {op.error ? <Text type="danger">{op.error}</Text> : null}
      </div>
    </div>
  )
}

function ResultRow({ item }: { item: ProposalResult }) {
  const icon =
    item.status === 'applied' ? (
      <CheckCircleOutlined style={{ color: 'var(--ant-color-success)' }} />
    ) : item.status === 'skipped' ? (
      <MinusCircleOutlined style={{ color: 'var(--ant-color-text-tertiary)' }} />
    ) : (
      <CloseCircleOutlined style={{ color: 'var(--ant-color-error)' }} />
    )
  return (
    <div className="op-result">
      {icon}
      <div className="op-result__body">
        <Text>{item.summary || item.op_id}</Text>
        <Text type="secondary">{item.message}</Text>
      </div>
    </div>
  )
}
