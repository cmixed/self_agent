import { App, Button, Card, Segmented, Space, Table, Tag, Typography } from 'antd'
import type { Key } from 'react'
import { useCallback, useEffect, useRef, useState } from 'react'

import EmptyState from '../components/EmptyState'
import { usePageActive } from '../components/PageActivity'
import { usePageRefresh } from '../hooks/usePageRefresh'
import ErrorNotice from '../components/ErrorNotice'
import PageContainer from '../components/PageContainer'
import { usePageSearch, usePageSearchRegistration } from '../components/PageSearch'
import PageTabs from '../components/PageTabs'
import StatusTag from '../components/StatusTag'
import { useViewStack } from '../components/ViewStack'
import { prefetchOverlay } from '../pages/preload'
import { ApiError, deleteTasks, listTasks } from '../services/api'
import { PAGE_MAX_WIDTHS } from '../theme/config'
import { useTaskList } from '../state/taskRun'
import type { OutputMode, TaskSummary } from '../types/api'
import { formatDateTime, formatDuration, taskDurationSeconds } from '../utils/format'
import { deletableTaskIds, pruneSelection, toggleAllSelection } from '../utils/taskSelection'

const { Text } = Typography

const PAGE_EYEBROW = '任务历史'
const PAGE_TITLE = '查看过去任务的执行状态与结果'
const PAGE_DESCRIPTION = '支持按状态筛选；点击任务可查看正文、来源与校验结论；勾选后可批量删除。'
const PAGE_MAX_WIDTH = PAGE_MAX_WIDTHS.history
const PAGE_SIZE = 10

export default function HistoryPage() {
  const { openTask } = useViewStack()
  const { message, modal } = App.useApp()
  const [tasks, setTasks] = useState<TaskSummary[]>([])
  // 首帧就进入加载态：避免先渲染「还没有任务记录」再变成表格
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const { keyword } = usePageSearch()
  const [statusFilter, setStatusFilter] = useState('all')
  const [outputMode, setOutputMode] = useState<OutputMode>('generate')
  const [selected, setSelected] = useState<string[]>([])
  const [deleting, setDeleting] = useState(false)
  const [page, setPage] = useState(1)
  const active = usePageActive()

  usePageSearchRegistration('搜索任务内容')

  const { tasksVersion, refreshTasks } = useTaskList()

  const refresh = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) setLoading(true)
      setError(null)
      try {
        const data = await listTasks(100, undefined, outputMode)
        setTasks(data.tasks)
      } catch (err) {
        setError(err instanceof ApiError ? err.message : '加载任务历史失败')
      } finally {
        if (!options?.silent) setLoading(false)
      }
    },
    [outputMode],
  )

  useEffect(() => {
    void refresh()
  }, [refresh])

  usePageRefresh(refresh)

  // 任务开始 / 结束（tasksVersion 变化）时静默刷新；隐藏页不拉取，回到前台
  // active 变化会再触发一次，恰好补上隐藏期间错过的更新
  const versioned = useRef(false)
  useEffect(() => {
    if (!versioned.current) {
      versioned.current = true
      return
    }
    if (!active) return
    void refresh({ silent: true })
  }, [active, refresh, tasksVersion])

  const visibleTasks = tasks.filter((task) => {
    if (statusFilter !== 'all' && task.status !== statusFilter) return false
    if (keyword.trim() && !task.query.toLowerCase().includes(keyword.trim().toLowerCase())) {
      return false
    }
    return true
  })

  // 运行中的任务不能删（执行线程还在写库），因此不参与勾选与「全选」
  const deletableIds = deletableTaskIds(visibleTasks)
  const allSelected = deletableIds.length > 0 && selected.length === deletableIds.length
  const runningCount = visibleTasks.length - deletableIds.length

  // 选中的任务必须仍然可删：刷新后任务被别处删掉、或刚开始运行，都要从选区里剔掉，
  // 否则「已选 N 项」会把用户点不到的行也算进去
  useEffect(() => {
    setSelected((prev) => pruneSelection(prev, tasks))
  }, [tasks])

  // 换筛选条件就清空选区：勾选跨筛选保留，会让「删除」作用到看不见的任务上
  useEffect(() => {
    setSelected([])
    setPage(1)
  }, [keyword, statusFilter, outputMode])

  // 删到最后一条时页码可能越界，回退到仍存在的最后一页
  const pageCount = Math.max(1, Math.ceil(visibleTasks.length / PAGE_SIZE))
  useEffect(() => {
    setPage((current) => Math.min(current, pageCount))
  }, [pageCount])

  const counts = {
    all: tasks.length,
    running: tasks.filter((task) => task.status === 'running').length,
    completed: tasks.filter((task) => task.status === 'completed').length,
    cancelled: tasks.filter((task) => task.status === 'cancelled').length,
    failed: tasks.filter((task) => task.status === 'failed').length,
  }

  const removeTasks = useCallback(
    async (taskIds: string[]) => {
      setDeleting(true)
      try {
        const result = await deleteTasks(taskIds)
        setSelected((prev) => prev.filter((taskId) => !result.deleted.includes(taskId)))
        if (result.deleted.length > 0) {
          message.success(`已删除 ${result.deleted.length} 条任务记录`)
        }
        if (result.running.length > 0) {
          message.warning(`${result.running.length} 条任务正在运行，未删除；请先取消再删`)
        }
        if (result.missing.length > 0) {
          message.info(`${result.missing.length} 条任务已不存在，列表已更新`)
        }
        await refresh({ silent: true })
        // 「最近任务」与顶栏胶囊共享同一份列表，删除后要一起更新
        void refreshTasks()
      } catch (err) {
        message.error(err instanceof ApiError ? err.message : '删除任务失败')
      } finally {
        setDeleting(false)
      }
    },
    [message, refresh, refreshTasks],
  )

  const confirmDelete = useCallback(
    (taskIds: string[]) => {
      const picked = tasks.filter((task) => taskIds.includes(task.task_id))
      const preview = picked.slice(0, 3)
      modal.confirm({
        title: `删除 ${taskIds.length} 条任务记录？`,
        okText: '删除',
        okButtonProps: { danger: true },
        cancelText: '取消',
        content: (
          <div className="bulk-confirm">
            <p>任务正文、运行记录与执行检查点会一并删除，无法恢复。</p>
            {preview.length > 0 && (
              <ul>
                {preview.map((task) => (
                  <li key={task.task_id}>{task.query}</li>
                ))}
              </ul>
            )}
            {picked.length > preview.length && (
              <Text type="secondary">…另有 {picked.length - preview.length} 条</Text>
            )}
          </div>
        ),
        onOk: () => removeTasks(taskIds),
      })
    },
    [modal, removeTasks, tasks],
  )

  const toggleAll = useCallback(() => {
    setSelected((prev) => toggleAllSelection(prev, visibleTasks))
  }, [visibleTasks])

  return (
    <PageContainer
      eyebrow={PAGE_EYEBROW}
      title={PAGE_TITLE}
      description={PAGE_DESCRIPTION}
      maxWidth={PAGE_MAX_WIDTH}
      extra={
        <Space>
          <Segmented
            value={outputMode}
            onChange={(value) => {
              setOutputMode(value as OutputMode)
              setStatusFilter('all')
            }}
            options={[
              { label: '生成内容', value: 'generate' },
              { label: '原文输出', value: 'verbatim' },
            ]}
          />
        </Space>
      }
    >
      {error && (
        <ErrorNotice
          message={error}
          onClose={() => setError(null)}
          onRetry={() => void refresh()}
        />
      )}

      {/* 状态筛选是页面分区标签，统一放在内容区顶部（§17 导航分层） */}
      <PageTabs
        label="任务状态"
        activeKey={statusFilter}
        onChange={setStatusFilter}
        items={[
          {
            key: 'all',
            label: (
              <>
                全部 <b>{counts.all}</b>
              </>
            ),
          },
          {
            key: 'running',
            label: (
              <>
                运行中 <b>{counts.running}</b>
              </>
            ),
          },
          {
            key: 'completed',
            label: (
              <>
                已完成 <b>{counts.completed}</b>
              </>
            ),
          },
          {
            key: 'cancelled',
            label: (
              <>
                已取消 <b>{counts.cancelled}</b>
              </>
            ),
          },
          {
            key: 'failed',
            label: (
              <>
                失败 <b>{counts.failed}</b>
              </>
            ),
          },
        ]}
      />

      <Card>
        {visibleTasks.length === 0 && !loading ? (
          <EmptyState
            title={
              tasks.length === 0
                ? outputMode === 'verbatim'
                  ? '还没有原文输出记录'
                  : '还没有任务记录'
                : '没有符合筛选条件的任务'
            }
            hint={tasks.length === 0 ? '先在「工作台」跑一个任务' : '试试清空搜索词或切换筛选条件'}
          />
        ) : (
          <>
            <div className="bulk-bar">
              <div className="bulk-bar__info">
                {selected.length > 0 ? (
                  <Text>
                    已选 <b>{selected.length}</b> 项，可删 {deletableIds.length} 条
                  </Text>
                ) : (
                  <Text type="secondary">
                    {runningCount > 0
                      ? `勾选后可批量删除；${runningCount} 条任务正在运行，需先取消`
                      : '勾选后可批量删除，全选覆盖当前筛选下的全部任务'}
                  </Text>
                )}
              </div>
              <Space size={8}>
                <Button size="small" onClick={toggleAll} disabled={deletableIds.length === 0}>
                  {allSelected ? '取消全选' : `全选 ${deletableIds.length} 条`}
                </Button>
                <Button
                  size="small"
                  danger
                  disabled={selected.length === 0}
                  loading={deleting}
                  onClick={() => confirmDelete(selected)}
                >
                  删除所选
                </Button>
              </Space>
            </div>
            <Table<TaskSummary>
              rowKey="task_id"
              dataSource={visibleTasks}
              loading={loading}
              // 不用 max-content：任务名一长，整表按最长那条撑到 1283，1440 下「删除」
              // 会被推到横向滚动区外。给一个最小宽，余量交给任务列（已开 ellipsis）
              scroll={{ x: 1040 }}
              rowSelection={{
                selectedRowKeys: selected,
                columnWidth: 48,
                onChange: (keys: Key[]) => setSelected(keys.map(String)),
                // 表头复选框保持 AntD 原生语义：只勾当前页。跨页「全选」交给工具栏
                // 那颗按钮——两者写同一份选区，而 rc-table 在表头点击时会先
                // onSelectAll 再 onChange，自定义 onSelectAll 会被随后的本页选中覆盖。
                getCheckboxProps: (record: TaskSummary) => ({
                  disabled: record.status === 'running',
                }),
              }}
              pagination={
                visibleTasks.length > PAGE_SIZE
                  ? {
                      pageSize: PAGE_SIZE,
                      showSizeChanger: false,
                      current: page,
                      onChange: setPage,
                    }
                  : false
              }
              onRow={(record) => ({
                onClick: (event) => {
                  // 勾选不该打开详情：选择列里的点击单独放行
                  if ((event.target as HTMLElement).closest('.ant-table-selection-column')) return
                  openTask(record.task_id)
                },
                onMouseEnter: () => prefetchOverlay('task'),
                style: { cursor: 'pointer' },
              })}
              columns={[
                {
                  title: '任务',
                  dataIndex: 'query',
                  key: 'query',
                  ellipsis: true,
                  render: (query: string, record: TaskSummary) => (
                    <Space size={6}>
                      {record.output_mode === 'verbatim' ? <Tag color="cyan">原文</Tag> : null}
                      <Text>{query}</Text>
                    </Space>
                  ),
                },
                {
                  title: '状态',
                  dataIndex: 'status',
                  key: 'status',
                  width: 100,
                  render: (status: string) => <StatusTag status={status} />,
                },
                {
                  title: '未通过章节',
                  dataIndex: 'failed_chapters',
                  key: 'failed_chapters',
                  width: 120,
                  render: (chapters: string[]) =>
                    chapters.length === 0 ? (
                      <Text type="secondary">—</Text>
                    ) : (
                      <Text type="warning">{chapters.join(', ')}</Text>
                    ),
                },
                {
                  title: '耗时',
                  key: 'duration',
                  width: 100,
                  render: (_, record) => (
                    <Text type="secondary">
                      {formatDuration(taskDurationSeconds(record.created_at, record.finished_at))}
                    </Text>
                  ),
                },
                {
                  title: '创建时间',
                  dataIndex: 'created_at',
                  key: 'created_at',
                  width: 170,
                  render: (value: string) => <Text type="secondary">{formatDateTime(value)}</Text>,
                },
                {
                  title: '操作',
                  key: 'action',
                  // 实测两个 link 按钮（详情 / 删除）+ 单元格内边距需要 152，给 116 会被裁
                  width: 152,
                  render: (_, record) => (
                    <Space size={0}>
                      <Button
                        type="link"
                        onClick={(event) => {
                          event.stopPropagation()
                          openTask(record.task_id)
                        }}
                      >
                        详情
                      </Button>
                      <Button
                        type="link"
                        danger
                        disabled={record.status === 'running'}
                        onClick={(event) => {
                          event.stopPropagation()
                          confirmDelete([record.task_id])
                        }}
                      >
                        删除
                      </Button>
                    </Space>
                  ),
                },
              ]}
            />
          </>
        )}
      </Card>
    </PageContainer>
  )
}
