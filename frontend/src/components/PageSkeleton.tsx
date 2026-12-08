import type { ReactNode } from 'react'

import type { PageKey } from '../state/nav'

/**
 * 页面懒加载占位：按 page key 渲染与真实页面同构的骨架，替换时不跳高度。
 *
 * **尺寸全部来自实测**（1440×980，2026-12-08 量取），不是估的：
 *
 * - 分区标签栏：容器高 44（5px 内边距 + 34px 标签），标签 `flex: 1 1 0` **均分宽度**
 * - 卡片：圆角同 `--ws-radius-lg`，内边距 20（`size="small"` 为 12）
 * - 表格：表头 47（middle）/ 43（small），行高 69（两行文本）/ 55（单行）/ 49，
 *   **行与行之间没有间距**，只有 1px 分隔线
 * - 标签栏与卡片间距：32（`--ws-space-4`）
 *
 * 此前的实现错在「自己另定一套尺寸」：标签固定 72px 宽、26px 高、表格行之间留 8px，
 * 于是骨架和真实内容两张皮，替换时整块往下跳。现在每个单元都对齐真实布局。
 *
 * 只画结构，样式全部走 --ws-* 角色；aria-hidden 不进入无障碍树。
 */
export interface PageSkeletonProps {
  page?: PageKey
}

/** 分区标签栏：度量与 `.tabbar` / `.tabbar__item` 一一对应，宽度由 flex 均分。 */
function Tabs({ count = 4 }: { count?: number }) {
  return (
    <div className="sk-tabs" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="sk-tab" />
      ))}
    </div>
  )
}

/** 卡片头部占位：真实 AntD Card head 的 min-height 是 38（size=small）/ 56（默认）。 */
function PanelHead({ height = 56, gap = 12 }: { height?: number; gap?: number }) {
  return (
    <div className="sk-panel__head" style={{ height, marginBottom: gap }} aria-hidden="true">
      <div className="sk-line" style={{ width: 132 }} />
      <div className="sk-line sk-line--btn" />
    </div>
  )
}

/** 正文占位行，用于说明段落。 */
function Lines({ count = 2, width = '72%' }: { count?: number; width?: string }) {
  return (
    <div className="sk-lines" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div
          key={index}
          className="sk-line"
          style={{ width: index === count - 1 ? '48%' : width }}
        />
      ))}
    </div>
  )
}

/**
 * 表格占位。
 *
 * 行内必须放几条「单元格」短条：整行是一块同色时，行与表头、行与行之间没有区别，
 * 看上去像几个大色块而不是一张表。短条用比行底更亮一档的面色。
 */
function Table({
  rows = 4,
  head = true,
  headH = 47,
  rowH = 55,
}: {
  rows?: number
  head?: boolean
  headH?: number
  rowH?: number
}) {
  const cells = (
    <>
      <span className="sk-cell" style={{ width: 108 }} />
      <span className="sk-cell" style={{ width: 76 }} />
      <span className="sk-cell" style={{ width: 64 }} />
    </>
  )
  return (
    <div className="sk-table" aria-hidden="true">
      {head ? (
        <div className="sk-table__head" style={{ height: headH }}>
          {cells}
        </div>
      ) : null}
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="sk-table__row" style={{ height: rowH }}>
          {cells}
        </div>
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

/** 顶部横向条：对应知识库的 StatStrip 指标条、模型服务的「当前使用」提示条。 */
function ToolsBar({ height }: { height: number }) {
  return <div className="sk-tools" style={{ height }} aria-hidden="true" />
}

function KnowledgeSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--knowledge" aria-hidden="true">
      <Tabs count={3} />
      <ToolsBar height={75} />
      <div className="sk-kb-layout">
        <div className="sk-kb-side">
          <div className="sk-panel">
            <PanelHead height={38} />
            <div className="sk-rows">
              {Array.from({ length: 6 }, (_, index) => (
                <div
                  key={index}
                  className="sk-row"
                  style={{ width: 156 - index * 10, height: 34 }}
                />
              ))}
            </div>
          </div>
          <CardBlock height={258} />
        </div>
        <div className="sk-kb-main">
          {/* 右卡是默认尺寸：卡头 56，卡头与表头之间还有筛选条与一段说明（合计 148） */}
          <div className="sk-panel">
            <PanelHead height={56} />
            <div className="sk-tools-gap">
              <ToolsBar height={100} />
            </div>
            <Lines count={2} width="58%" />
            <Table rows={4} headH={43} rowH={49} />
          </div>
          <CardBlock height={249} />
        </div>
      </div>
    </div>
  )
}

function PresetsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--presets" aria-hidden="true">
      <Tabs count={2} />
      <div className="sk-panel">
        <Lines count={1} width="60%" />
      </div>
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
      <Tabs count={5} />
      <div className="sk-panel">
        <PanelHead height={56} />
        <Table rows={10} headH={43} rowH={55} />
      </div>
    </div>
  )
}

function SkillsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--skills" aria-hidden="true">
      <Tabs count={3} />
      <div className="sk-panel">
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
      <div className="sk-panel">
        <Table rows={5} head={false} rowH={55} />
      </div>
    </div>
  )
}

/** 团队管理：5 个分区，当前分区是一张卡片包一张成员表（两行文本行高 69）。 */
function TeamSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--team" aria-hidden="true">
      <Tabs count={5} />
      <div className="sk-panel">
        <Table rows={9} headH={47} rowH={69} />
      </div>
    </div>
  )
}

/**
 * 接入与自动化：3 个分区，默认落在「AI 助理」——一张小卡（说明 + 输入框 + 示例 + 按钮）
 * 加下方空状态，不是表格。这里必须画成面板形态，否则从骨架切到真内容会整块换形。
 */
function IntegrationsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--integrations" aria-hidden="true">
      <Tabs count={3} />
      <div className="sk-panel sk-panel--small">
        <Lines count={2} width="64%" />
        <div className="sk-input" />
        <div className="sk-chip-row">
          <div className="sk-chip" />
          <div className="sk-chip" />
          <div className="sk-chip" />
        </div>
        <div className="sk-line sk-line--btn sk-line--btn-primary" />
      </div>
      <div className="sk-empty">
        <div className="sk-empty__mark" />
        <div className="sk-line" style={{ width: 220 }} />
      </div>
    </div>
  )
}

/** 模型服务：顶部「当前使用」提示条 + 服务表格卡（带卡头）+ 模板卡，无分区标签。 */
function ProvidersSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--providers" aria-hidden="true">
      <ToolsBar height={97} />
      <div className="sk-panel">
        <PanelHead height={56} gap={28} />
        <Table rows={4} headH={43} rowH={43} />
      </div>
      <CardBlock height={167} />
    </div>
  )
}

/** 设置：5 个分区 + 两张设置卡（页面 max-width 1080）。 */
function SettingsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--settings" aria-hidden="true">
      <Tabs count={5} />
      <CardBlock height={216} />
      <CardBlock height={146} />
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
      <Tabs count={4} />
      <div className="sk-panel">
        <Table rows={4} />
      </div>
    </div>
  )
}

export default function PageSkeleton({ page }: PageSkeletonProps) {
  const Skeleton = page ? SKELETONS[page] : undefined
  return Skeleton ? <Skeleton /> : <ListFallback />
}
