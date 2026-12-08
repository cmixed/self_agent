import { Button, Empty, Popover, Space, Spin, Tooltip } from 'antd'
import { useMemo, useState } from 'react'

import { CAPABILITY } from '../theme/config'
import type { DocumentCaps, GraphEdge, GraphNode, ShareGraphData } from '../types/api'

/**
 * 共享关系图：知识库 / 分组 / 成员 三列布局。
 *
 * - 不引入力导向库：关系数量不大，固定三列反而更好读（库 → 通过什么 → 给到谁）；
 * - 列序是「库在最左」，因为管理员的问题是「这个库给了谁」，起点应当是库而不是人；
 * - 边的颜色表示授予的能力，虚线表示「待审批」；
 * - 关系多的时候只在悬停时看文字，避免标签互相压住。
 */

const NODE_W = 240
/** 分组节点要容纳「标题 / 人数 / 成员名单」三行，其余节点只占两行 */
const GROUP_H = 62
const PLAIN_H = 46
/** 节点内直接展示的成员上限，超出的进 Tooltip 浮窗 */
const MEMBER_LIMIT = 2
const NODE_GAP = 12
const COL_GAP = 110
const PAD = 12
/** 顶部列标题（人 / 分组 / 知识库）占的高度 */
const HEAD = 26

/** 分组 / 全团队需要第三行放成员名单，人 / 库两行足够，避免 9 人时整体过高 */
function nodeHeight(node: GraphNode): number {
  return node.type === 'group' || node.type === 'team' ? GROUP_H : PLAIN_H
}

// 颜色来自色板（theme/config.ts），组件只引用，不写裸值。
// 待审批用橙色：在浅/深主题下都比灰色醒目，一眼区分「还没生效」。
const CAP_COLORS = CAPABILITY

function capKey(caps?: DocumentCaps | null): keyof typeof CAP_COLORS {
  if (!caps) return 'search'
  if (caps.write) return 'write'
  if (caps.read) return 'read'
  if (caps.list) return 'list'
  return 'search'
}

function capLabel(caps?: DocumentCaps | null): string {
  if (!caps) return ''
  if (caps.write) return '可编辑'
  if (caps.read) return '只读'
  if (caps.list) return '可检索 + 看列表'
  return '仅检索'
}

type Column = 'subject' | 'group' | 'kb'

/**
 * 列序：知识库 → 分组 → 成员。
 *
 * 三列宽、列间距完全一致，所以「顺序」是唯一的横向自由度：改这里即可整体镜像，
 * 位置、表头、连线都由它推导，不再各自写死坐标（旧实现把顺序散在 4 个地方，
 * 想换方向要改 4 处，迟早漏一处）。
 */
const COLUMN_ORDER: Column[] = ['kb', 'group', 'subject']

const COLUMN_TEXT: Record<Column, string> = {
  kb: '知识库',
  group: '分组',
  subject: '成员',
}

/** 第 index 列的左上角 x（表头中心 = 该值 + NODE_W / 2）。 */
function columnLeft(index: number): number {
  return PAD + index * (NODE_W + COL_GAP)
}

function columnOf(node: GraphNode): Column {
  if (node.type === 'kb') return 'kb'
  if (node.type === 'group' || node.type === 'team') return 'group'
  return 'subject'
}

interface Placed {
  node: GraphNode
  x: number
  y: number
  h: number
}

function layout(nodes: GraphNode[]): { placed: Map<string, Placed>; height: number } {
  const groups: Record<Column, GraphNode[]> = { subject: [], group: [], kb: [] }
  for (const node of nodes) {
    groups[columnOf(node)].push(node)
  }
  const columnHeight = (list: GraphNode[]) =>
    list.reduce((sum, node) => sum + nodeHeight(node), 0) + Math.max(list.length - 1, 0) * NODE_GAP
  const tallest = Math.max(
    columnHeight(groups.subject),
    columnHeight(groups.group),
    columnHeight(groups.kb),
    1,
  )
  const height = HEAD + PAD * 2 + tallest
  const placed = new Map<string, Placed>()
  for (const column of COLUMN_ORDER) {
    const list = groups[column]
    if (list.length === 0) continue
    const x = columnLeft(COLUMN_ORDER.indexOf(column))
    const total = columnHeight(list)
    let cursor = HEAD + (height - HEAD - total) / 2
    for (const node of list) {
      const h = nodeHeight(node)
      placed.set(node.id, { node, x, y: cursor, h })
      cursor += h + NODE_GAP
    }
  }
  return { placed, height }
}

function usePaths(edges: GraphEdge[], placed: Map<string, Placed>) {
  return useMemo(() => {
    const items: {
      edge: GraphEdge
      fromId: string
      toId: string
      d: string
      color: string
      dashed: boolean
      label: string
      labelWidth: number
      labelX: number
      labelY: number
    }[] = []
    for (const edge of edges) {
      // 箭头统一指向「接收方」，让箭头顺着 库 → 组 → 人 的阅读方向落下：
      // - 共享边（kind=share）：数据方向是「主体 → 库」，画成「库 → 主体」，读作「这个库给了谁」
      // - 成员边（kind=member）：数据方向是「人 → 组」，本来就是往组里收，保持原样
      const isMember = edge.kind === 'member'
      const fromId = isMember ? edge.source : edge.target
      const toId = isMember ? edge.target : edge.source
      const from = placed.get(fromId)
      const to = placed.get(toId)
      if (!from || !to) continue
      // 起止侧由「哪边在左」决定。列序改成库在最左后，成员边的 source（人）落到 target（组）
      // 右边，若仍固定「source 右边缘 → target 左边缘」，曲线会从节点外侧兜回来穿过节点。
      const forward = from.x < to.x
      const x1 = forward ? from.x + NODE_W : from.x
      const y1 = from.y + from.h / 2
      const x2 = forward ? to.x : to.x + NODE_W
      const y2 = to.y + to.h / 2
      const dx = Math.max(24, Math.abs(x2 - x1) / 2)
      const c1 = forward ? x1 + dx : x1 - dx
      const c2 = forward ? x2 - dx : x2 + dx
      const pending = edge.status === 'pending'
      const label = pending ? '待审批' : capLabel(edge.caps)
      items.push({
        edge,
        fromId,
        toId,
        d: `M ${x1} ${y1} C ${c1} ${y1}, ${c2} ${y2}, ${x2} ${y2}`,
        color: pending ? CAP_COLORS.pending : CAP_COLORS[capKey(edge.caps)],
        dashed: pending,
        label,
        labelWidth: label.length * 11 + 12,
        labelX: (x1 + x2) / 2,
        labelY: (y1 + y2) / 2,
      })
    }
    // 标签横向位置接近时垂直错开：多条共享边的能力标签不再叠成一团
    items.sort((a, b) => a.labelX - b.labelX)
    for (let index = 1; index < items.length; index += 1) {
      const previous = items[index - 1]
      const current = items[index]
      if (
        Math.abs(current.labelX - previous.labelX) < 70 &&
        Math.abs(current.labelY - previous.labelY) < 14
      ) {
        current.labelY = previous.labelY + 16
      }
    }
    return items
  }, [edges, placed])
}

const NODE_STYLE: Record<
  GraphNode['type'],
  { fill: string; stroke: string; sub: string; badge: string }
> = {
  user: {
    fill: 'var(--ant-color-bg-container)',
    stroke: 'var(--ant-color-border)',
    sub: '成员',
    badge: '人',
  },
  group: {
    fill: 'var(--ant-color-primary-bg)',
    stroke: 'var(--ant-color-primary-border)',
    sub: '分组',
    badge: '组',
  },
  team: {
    fill: 'var(--ant-color-primary-bg)',
    stroke: 'var(--ant-color-primary)',
    sub: '全团队',
    badge: '全员',
  },
  kb: {
    fill: 'var(--ant-color-bg-container)',
    stroke: 'var(--ant-color-border)',
    sub: '知识库',
    badge: '库',
  },
}

export default function ShareGraph({
  graph,
  loading = false,
  onSelectKb,
  onSelectNode,
  selectedNodeId,
  onDecideShare,
  busyShareId,
  focusPending = false,
  focusedEdgeId,
}: {
  graph: ShareGraphData | null
  loading?: boolean
  /** 点击知识库节点跳到知识库页（知识库页用） */
  onSelectKb?: (kbId: string) => void
  /** 点击任意节点切换选中（团队管理页用），再次点击同一节点取消 */
  onSelectNode?: (node: GraphNode | null) => void
  selectedNodeId?: string | null
  /** 待审批边直接审批：参数是 share 边与是否批准 */
  onDecideShare?: (edge: GraphEdge, approve: boolean) => void
  /** 正在处理的 share_id，用于按钮 loading */
  busyShareId?: string
  /** 「只看待审批」聚焦开关：高亮所有待审批边及其涉及节点，其余淡化 */
  focusPending?: boolean
  /** 待审批聚焦模式下选中的单条边 share_id：只高亮这一条涉及的部分 */
  focusedEdgeId?: string | null
}) {
  const shareEdges = useMemo(
    () => (graph?.edges ?? []).filter((edge) => edge.kind === 'share'),
    [graph],
  )
  // 共享给全团队的知识库：source 是 team 节点（team:*）的 share 边。
  // C 方案：不在悬停时逐个点亮成员，改为在库节点上常驻「全员可见」徽标表达。
  const teamSharedKbIds = useMemo(() => {
    const teamIds = new Set(
      (graph?.nodes ?? []).filter((node) => node.type === 'team').map((node) => node.id),
    )
    return new Set(
      (graph?.edges ?? [])
        .filter((edge) => edge.kind === 'share' && teamIds.has(edge.source))
        .map((edge) => edge.target),
    )
  }, [graph])
  const { placed, height } = useMemo(() => layout(graph?.nodes ?? []), [graph])
  const paths = usePaths(graph?.edges ?? [], placed)
  const width = NODE_W * 3 + COL_GAP * 2 + PAD * 2
  // 关系少时直接标出能力；多了静态能力标签会挤成一团，改为悬停看详情。
  // 例外：待审批边始终显示「待审批」标签——这是管理员最需要第一眼看到的状态，
  // 不能被数量阈值隐藏（普通能力标签仍受阈值限制）。
  const showLabels = shareEdges.length <= 6

  // 「只看待审批」聚焦集合：所有待审批边 + 两端节点，组/全团队发起的连带其成员节点。
  // 用于聚焦开关开启时高亮，其余节点淡化。
  const pendingRelated = useMemo(() => {
    const nodes = new Set<string>()
    const edges = new Set<string>()
    const allEdges = graph?.edges ?? []
    const pending = allEdges.filter((edge) => edge.kind === 'share' && edge.status === 'pending')
    for (const edge of pending) {
      edges.add(edge.id)
      nodes.add(edge.source)
      nodes.add(edge.target)
      // 组/全团队发起的待审批：连带其成员；用户或直连库发起的没有成员连线
      const sourceNode = placed.get(edge.source)?.node
      if (sourceNode?.type === 'group' || sourceNode?.type === 'team') {
        for (const memberEdge of allEdges) {
          if (memberEdge.kind === 'member' && memberEdge.target === edge.source) {
            edges.add(memberEdge.id)
            nodes.add(memberEdge.source)
            nodes.add(memberEdge.target)
          }
        }
        // 全团队没有成员连线（team:* 只有库边），把全部成员节点纳入聚焦
        if (sourceNode?.type === 'team') {
          for (const placedItem of placed.values()) {
            if (columnOf(placedItem.node) === 'subject') nodes.add(placedItem.node.id)
          }
        }
      }
    }
    return { nodes, edges }
  }, [graph, placed])

  // 聚焦/悬停的关联集合，其余淡化。两种来源（聚焦优先）：
  // 1) focusPending：待审批涉及的全部节点/边；
  // 2) hovered 节点：从两端做有限两跳传播，补齐「成员 ↔ 分组 ↔ 库」关系。
  const [hovered, setHovered] = useState<string | null>(null)
  const related = useMemo(() => {
    // 来源 1（最高优先级）：选中某一条待审批——只高亮这条边涉及的部分，避免多条并集过乱
    if (focusedEdgeId) {
      const edge = (graph?.edges ?? []).find((item) => item.id === focusedEdgeId)
      if (!edge) return null
      const nodes = new Set<string>([edge.source, edge.target])
      const edges = new Set<string>([edge.id])
      const sourceNode = placed.get(edge.source)?.node
      if (sourceNode?.type === 'group' || sourceNode?.type === 'team') {
        for (const memberEdge of graph?.edges ?? []) {
          if (memberEdge.kind === 'member' && memberEdge.target === edge.source) {
            edges.add(memberEdge.id)
            nodes.add(memberEdge.source)
            nodes.add(memberEdge.target)
          }
        }
        if (sourceNode?.type === 'team') {
          for (const placedItem of placed.values()) {
            if (columnOf(placedItem.node) === 'subject') nodes.add(placedItem.node.id)
          }
        }
      }
      return { nodes, edges }
    }

    // 来源 2：「只看待审批」聚焦开关（未选具体某条时显示全部待审批并集）
    if (focusPending) return pendingRelated

    const nodes = new Set<string>()
    const edges = new Set<string>()
    const addEdge = (edge: GraphEdge) => {
      edges.add(edge.id)
      nodes.add(edge.source)
      nodes.add(edge.target)
    }

    // 来源 2：悬停某节点
    if (!hovered) return null
    const hoveredNode = placed.get(hovered)?.node
    if (!hoveredNode) return null
    const hoveredColumn = columnOf(hoveredNode)
    nodes.add(hovered)

    const incident = (graph?.edges ?? []).filter(
      (edge) => edge.source === hovered || edge.target === hovered,
    )
    incident.forEach(addEdge)

    const outerColumn =
      hoveredColumn === 'subject' ? 'kb' : hoveredColumn === 'kb' ? 'subject' : null
    if (outerColumn) {
      const groupIds = new Set<string>()
      for (const edge of incident) {
        const otherId = edge.source === hovered ? edge.target : edge.source
        const other = placed.get(otherId)?.node
        if (other && columnOf(other) === 'group') groupIds.add(otherId)
      }
      if (groupIds.size > 0) {
        for (const edge of graph?.edges ?? []) {
          if (!groupIds.has(edge.source) && !groupIds.has(edge.target)) continue
          const sourceNode = placed.get(edge.source)?.node
          const targetNode = placed.get(edge.target)?.node
          const sourceColumn = sourceNode ? columnOf(sourceNode) : null
          const targetColumn = targetNode ? columnOf(targetNode) : null
          if (sourceColumn !== outerColumn && targetColumn !== outerColumn) continue
          addEdge(edge)
        }
      }
    }
    return { nodes, edges }
  }, [hovered, focusPending, focusedEdgeId, pendingRelated, graph, placed])

  if (loading) {
    return (
      <div className="share-graph share-graph--loading">
        <Spin />
      </div>
    )
  }
  if (!graph || graph.nodes.length === 0) {
    return <Empty description="还没有可展示的共享关系" />
  }

  return (
    <div className="share-graph">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        role="img"
        aria-label="知识库共享关系图"
        style={{ maxHeight: 720 }}
      >
        <defs>
          {Object.entries(CAP_COLORS).map(([key, color]) => (
            <marker
              key={key}
              id={`arrow-${key}`}
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="5"
              markerHeight="5"
              orient="auto-start-reverse"
            >
              <path d="M0 1 L9 5 L0 9 z" fill={color} />
            </marker>
          ))}
        </defs>

        {COLUMN_ORDER.map((column, index) => (
          <text
            key={column}
            x={columnLeft(index) + NODE_W / 2}
            y={15}
            textAnchor="middle"
            fontSize="11"
            fill="var(--ant-color-text-tertiary)"
          >
            {COLUMN_TEXT[column]}
          </text>
        ))}

        {paths.map((item) => {
          const isMember = item.edge.kind === 'member'
          const from = placed.get(item.fromId)?.node
          const to = placed.get(item.toId)?.node
          const highlighted = related?.edges.has(item.edge.id) ?? false
          const dimmed = related !== null && !highlighted
          // 待审批边常驻加粗（C）；被聚焦时再粗一档
          const isPendingEdge = !isMember && item.dashed
          const edgeWidth =
            (isMember ? 1.2 : 1.6) + (isPendingEdge ? 0.6 : 0) + (highlighted ? 0.9 : 0)
          const edgeNode = (
            <g key={item.edge.id}>
              {isMember ? (
                <title>{`${from?.label ?? ''} 是 ${to?.label ?? ''} 的成员`}</title>
              ) : null}
              <path
                d={item.d}
                fill="none"
                stroke={isMember ? 'var(--ant-color-text-quaternary)' : item.color}
                strokeWidth={edgeWidth}
                strokeDasharray={item.dashed ? '4 4' : undefined}
                strokeLinecap="round"
                markerEnd={
                  isMember
                    ? undefined
                    : `url(#arrow-${item.dashed ? 'pending' : capKey(item.edge.caps)})`
                }
                opacity={dimmed ? 0.08 : isMember ? 0.8 : 0.95}
              />
              {isMember ? null : (
                // 透明粗线扩大命中区：1.6px 的边太细，鼠标很难悬停
                <path
                  d={item.d}
                  fill="none"
                  stroke="transparent"
                  strokeWidth={12}
                  pointerEvents="stroke"
                />
              )}
              {(showLabels || item.dashed) && !isMember ? (
                <>
                  <rect
                    x={item.labelX - item.labelWidth / 2}
                    y={item.labelY - 8}
                    width={item.labelWidth}
                    height={16}
                    rx={8}
                    fill="var(--ant-color-bg-elevated)"
                    stroke={item.color}
                    strokeWidth={1}
                    opacity={dimmed ? 0.08 : 0.96}
                  />
                  <text
                    x={item.labelX}
                    y={item.labelY + 3}
                    textAnchor="middle"
                    fontSize="10"
                    fill={item.color}
                    opacity={dimmed ? 0.12 : 1}
                  >
                    {item.label}
                  </text>
                </>
              ) : null}
            </g>
          )
          if (isMember) return edgeNode
          const tip = (
            <div className="share-graph__tip">
              <strong>
                {from?.label ?? ''} → {to?.label ?? ''}
              </strong>
              <div>{item.dashed ? '待审批' : `能力：${capLabel(item.edge.caps)}`}</div>
              {item.edge.requested_by_name ? (
                <div>发起人：{item.edge.requested_by_name}</div>
              ) : null}
            </div>
          )
          // 待审批边：点击弹出审批浮层，直接在图上处理，不用切回表格
          if (item.dashed && onDecideShare) {
            return (
              <Popover
                key={item.edge.id}
                trigger="click"
                placement="top"
                content={
                  <div className="share-graph__decide">
                    {tip}
                    <Space size={8}>
                      <Button
                        type="primary"
                        size="small"
                        loading={busyShareId === item.edge.id}
                        onClick={(event) => {
                          event.stopPropagation()
                          onDecideShare(item.edge, true)
                        }}
                      >
                        批准
                      </Button>
                      <Button
                        size="small"
                        danger
                        disabled={busyShareId === item.edge.id}
                        onClick={(event) => {
                          event.stopPropagation()
                          onDecideShare(item.edge, false)
                        }}
                      >
                        驳回
                      </Button>
                    </Space>
                  </div>
                }
              >
                {edgeNode}
              </Popover>
            )
          }
          return (
            <Tooltip key={item.edge.id} title={tip}>
              {edgeNode}
            </Tooltip>
          )
        })}

        {[...placed.values()].map(({ node, x, y, h }) => {
          const style = NODE_STYLE[node.type]
          const names = node.members ?? []
          const withMembers = (node.type === 'group' || node.type === 'team') && names.length > 0
          const visible = names.slice(0, MEMBER_LIMIT)
          const extra = names.length - visible.length
          const memberText = `${visible.join('、')}${extra > 0 ? ` +${extra}` : ''}`
          const shortMemberText =
            memberText.length > 20 ? `${memberText.slice(0, 19)}…` : memberText
          const sub =
            node.type === 'kb'
              ? `${node.document_count ?? 0} 篇 · ${node.owner_name || '未知库主'}`
              : node.type === 'group'
                ? `${node.member_count ?? 0} 人`
                : node.type === 'team'
                  ? `${node.member_count ?? 0} 人可见`
                  : node.is_me
                    ? '我'
                    : style.sub
          const isHovered = hovered === node.id
          const isRelated = related?.nodes.has(node.id) ?? false
          const isDimmed = related !== null && !isRelated
          const isSelected = selectedNodeId === node.id
          const nodeEmphasized = isSelected || isRelated || isHovered
          // 团队页：任意节点可选中做联动；知识库页：仅库节点可点击跳转
          const selectable = Boolean(onSelectNode) || (node.type === 'kb' && Boolean(onSelectKb))
          // 全团队共享的库常驻徽标；标题相应截短，避免与右上角徽标重叠
          const hasTeamBadge = node.type === 'kb' && teamSharedKbIds.has(node.id)
          const labelMax = hasTeamBadge ? 10 : 16
          const graphNode = (
            <g
              key={node.id}
              transform={`translate(${x}, ${y})`}
              className={
                selectable
                  ? `share-graph__node--clickable${isSelected ? ' is-selected' : ''}`
                  : undefined
              }
              opacity={isDimmed ? 0.18 : 1}
              onMouseEnter={() => setHovered(node.id)}
              onMouseLeave={() => setHovered(null)}
              onClick={
                onSelectNode
                  ? () => onSelectNode(isSelected ? null : node)
                  : node.type === 'kb' && onSelectKb
                    ? () => onSelectKb(node.id.replace('kb:', ''))
                    : undefined
              }
            >
              {withMembers ? null : (
                <title>{`${node.label}${node.type === 'kb' ? `（${node.document_count ?? 0} 篇文档）` : ''}`}</title>
              )}
              <rect
                width={NODE_W}
                height={h}
                rx={10}
                fill={style.fill}
                // 用 primary-text 而不是 primary：深色下 #0f766e 描边在深底上看不见
                stroke={
                  nodeEmphasized || node.is_me ? 'var(--ant-color-primary-text)' : style.stroke
                }
                strokeWidth={isSelected ? 2.5 : isHovered || isRelated ? 2 : node.is_me ? 1.5 : 1}
              />
              <text
                x={16}
                y={withMembers ? 19 : 24}
                fontSize="13"
                fill="var(--ant-color-text)"
                fontWeight={500}
              >
                {node.label.length > labelMax
                  ? `${node.label.slice(0, labelMax - 1)}…`
                  : node.label}
              </text>
              {hasTeamBadge ? (
                <>
                  <rect
                    x={NODE_W - 16 - 60}
                    y={13}
                    width={60}
                    height={18}
                    rx={9}
                    fill="var(--ant-color-primary-bg)"
                    stroke="var(--ant-color-primary-border)"
                  />
                  <text
                    x={NODE_W - 16 - 30}
                    y={25}
                    textAnchor="middle"
                    fontSize="10"
                    fill="var(--ant-color-primary-text)"
                  >
                    全员可见
                  </text>
                </>
              ) : null}
              <text
                x={16}
                y={withMembers ? 34 : 37}
                fontSize="11"
                fill="var(--ant-color-text-tertiary)"
              >
                {sub}
              </text>
              {withMembers ? (
                <text x={16} y={50} fontSize="10" fill="var(--ant-color-text-tertiary)">
                  {shortMemberText}
                </text>
              ) : null}
            </g>
          )
          if (!withMembers) return graphNode
          const hiddenCount = (node.member_count ?? 0) - names.length
          return (
            <Tooltip
              key={node.id}
              title={
                <div className="share-graph__tip">
                  <strong>{node.label}</strong>
                  <div>
                    成员（{names.length}）：{names.join('、')}
                  </div>
                  {hiddenCount > 0 ? (
                    <div className="share-graph__tip-note">
                      另有 {hiddenCount} 人（当前视角不可见）
                    </div>
                  ) : null}
                </div>
              }
            >
              {graphNode}
            </Tooltip>
          )
        })}
      </svg>

      <div className="share-graph__legend">
        <span className="share-graph__legend-item">
          <i style={{ background: CAP_COLORS.search }} />
          仅检索
        </span>
        <span className="share-graph__legend-item">
          <i style={{ background: CAP_COLORS.list }} />
          可检索 + 看列表
        </span>
        <span className="share-graph__legend-item">
          <i style={{ background: CAP_COLORS.read }} />
          只读
        </span>
        <span className="share-graph__legend-item">
          <i style={{ background: CAP_COLORS.write }} />
          可编辑
        </span>
        <span className="share-graph__legend-item">
          <i className="is-dashed" />
          待审批
        </span>
      </div>
    </div>
  )
}
