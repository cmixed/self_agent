import type { ReactNode } from 'react'

import type { PageKey } from '../state/nav'

/**
 * 页面懒加载占位：按 page key 渲染与真实页面同构的骨架，替换时不跳高度。
 * 九个页面各有专属形态（见 design.md §9）：
 * workspace / knowledge / presets / history / skills / memory / team / providers / settings。
 *
 * 只画结构，样式全部走 --ws-* 角色与布局变量；aria-hidden 不进入无障碍树。
 */
export interface PageSkeletonProps {
  page?: PageKey
}

function Tabs({ count = 4 }: { count?: number }) {
  return (
    <div className="sk-tabs" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="sk-tab" />
      ))}
    </div>
  )
}

function Toolbar({ width = '60%' }: { width?: string }) {
  return <div className="sk-toolbar" style={{ width }} aria-hidden="true" />
}

function Table({ rows = 4, head = true }: { rows?: number; head?: boolean }) {
  return (
    <div className="sk-table" aria-hidden="true">
      {head ? <div className="sk-table__head" /> : null}
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="sk-table__row" />
      ))}
    </div>
  )
}

function CardBlock({ height = 160 }: { height?: number }) {
  return <div className="sk-card" style={{ height }} aria-hidden="true" />
}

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
          <CardBlock height={180} />
          <CardBlock height={160} />
        </div>
        <div className="sk-kb-main">
          <Toolbar width="72%" />
          <Table rows={4} />
        </div>
      </div>
    </div>
  )
}

function PresetsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--presets" aria-hidden="true">
      <Tabs count={2} />
      <CardBlock height={52} />
      <div className="sk-preset-grid">
        <div className="sk-preset" />
        <div className="sk-preset" />
        <div className="sk-preset" />
      </div>
    </div>
  )
}

function HistorySkeleton() {
  return (
    <div className="page-skeleton page-skeleton--history" aria-hidden="true">
      <Toolbar width="46%" />
      <Tabs count={5} />
      <CardBlock height={360} />
    </div>
  )
}

function SkillsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--skills" aria-hidden="true">
      <Tabs count={3} />
      <div className="sk-card sk-card--panel">
        <div className="sk-skill-grid">
          <div className="sk-skill" />
          <div className="sk-skill" />
          <div className="sk-skill" />
          <div className="sk-skill" />
        </div>
      </div>
    </div>
  )
}

function MemorySkeleton() {
  return (
    <div className="page-skeleton page-skeleton--memory" aria-hidden="true">
      <Tabs count={2} />
      <div className="sk-card sk-card--panel">
        <Table rows={5} head={false} />
      </div>
    </div>
  )
}

function TeamSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--team" aria-hidden="true">
      <Tabs count={5} />
      <div className="sk-card sk-card--panel">
        <Table rows={5} />
      </div>
    </div>
  )
}

function IntegrationsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--integrations" aria-hidden="true">
      <Tabs count={3} />
      <div className="sk-card sk-card--panel">
        <Table rows={4} />
      </div>
    </div>
  )
}

function ProvidersSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--providers" aria-hidden="true">
      <div className="sk-card sk-card--panel">
        <div className="sk-section-title sk-section-title--short" />
        <Table rows={3} />
      </div>
      <CardBlock height={140} />
    </div>
  )
}

function SettingsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--settings" aria-hidden="true">
      <Tabs count={4} />
      <CardBlock height={200} />
      <CardBlock height={160} />
    </div>
  )
}

const SKELETONS: Partial<Record<PageKey, () => ReactNode>> = {
  workspace: WorkspaceSkeleton,
  knowledge: KnowledgeSkeleton,
  presets: PresetsSkeleton,
  history: HistorySkeleton,
  skills: SkillsSkeleton,
  memory: MemorySkeleton,
  team: TeamSkeleton,
  integrations: IntegrationsSkeleton,
  providers: ProvidersSkeleton,
  settings: SettingsSkeleton,
}

function ListFallback() {
  return (
    <div className="page-skeleton" aria-hidden="true">
      <Toolbar width="60%" />
      <Table rows={4} />
    </div>
  )
}

export default function PageSkeleton({ page }: PageSkeletonProps) {
  const Skeleton = page ? SKELETONS[page] : undefined
  return Skeleton ? <Skeleton /> : <ListFallback />
}
