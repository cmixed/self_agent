import type { PageKey } from '../state/nav'

/**
 * 页面懒加载占位：按真实页面形态渲染，避免「骨架两块 → 实际长页」的跳动。
 *
 * 四类形态（见 design.md §9）：
 * - workspace：创建任务大卡（输入区 + 两行控件）+ 一行三张预设卡；
 * - knowledge：左侧分类栏 + 右侧文档表格；
 * - list：预设 / 历史 / 技能 / 记忆 / 团队 / 模型服务，工具栏 + 表格；
 * - settings：窄表单列。
 *
 * 只画结构、不写死颜色 / 间距：全部走 --ws-* 角色与既有布局变量。
 * aria-hidden：占位不进入无障碍树。
 */
export interface PageSkeletonProps {
  page?: PageKey
}

const LIST_PAGES: ReadonlySet<PageKey> = new Set<PageKey>([
  'presets',
  'history',
  'skills',
  'memory',
  'team',
  'providers',
])

function WorkspaceSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--workspace" aria-hidden="true">
      <div className="sk-section-title" />
      <div className="sk-compose">
        <div className="sk-compose__input" />
        <div className="sk-compose__row" />
        <div className="sk-compose__row sk-compose__row--short" />
      </div>
      <div className="sk-section-title sk-section-title--short" />
      <div className="sk-preset-grid">
        <div className="sk-preset" />
        <div className="sk-preset" />
        <div className="sk-preset" />
      </div>
    </div>
  )
}

function KnowledgeSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--knowledge" aria-hidden="true">
      <div className="sk-kb-layout">
        <div className="sk-kb-side">
          <div className="sk-card" />
          <div className="sk-card" />
        </div>
        <div className="sk-kb-main">
          <div className="sk-toolbar" />
          <div className="sk-table">
            <div className="sk-table__head" />
            <div className="sk-table__row" />
            <div className="sk-table__row" />
            <div className="sk-table__row" />
          </div>
        </div>
      </div>
    </div>
  )
}

function ListSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--list" aria-hidden="true">
      <div className="sk-toolbar" />
      <div className="sk-table">
        <div className="sk-table__head" />
        <div className="sk-table__row" />
        <div className="sk-table__row" />
        <div className="sk-table__row" />
        <div className="sk-table__row" />
      </div>
    </div>
  )
}

function SettingsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--settings" aria-hidden="true">
      <div className="sk-card" />
      <div className="sk-card sk-card--short" />
    </div>
  )
}

export default function PageSkeleton({ page }: PageSkeletonProps) {
  if (page === 'workspace') return <WorkspaceSkeleton />
  if (page === 'knowledge') return <KnowledgeSkeleton />
  if (page === 'settings') return <SettingsSkeleton />
  if (page && LIST_PAGES.has(page)) return <ListSkeleton />
  return <ListSkeleton />
}
