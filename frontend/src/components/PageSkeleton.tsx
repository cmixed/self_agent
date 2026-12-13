import type { ReactNode } from 'react'

import { LAYOUT, PAGE_MAX_WIDTHS } from '../theme/config'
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
 *
 * 横向也必须对齐：外层套 `.page-container` 并按 `PAGE_MAX_WIDTHS` 限宽居中，
 * 与 `PageContainer` 完全一致——否则大屏下骨架贴左铺满、真内容居中，替换时向右跳。
 */
export interface PageSkeletonProps {
  page?: PageKey
}

/**
 * 分区标签栏：度量与 `.tabbar` / `.tabbar__item` 一一对应，宽度由 flex 均分。
 *
 * `extra` 对应真实的 `.tabbar__extra`（预设页右端三个状态胶囊）：它会吃掉标签区
 * 的宽度，不画它标签就会均分满宽，与真实不符。
 */
function Tabs({ count = 4, extra = false }: { count?: number; extra?: boolean }) {
  return (
    <div className="sk-tabs" aria-hidden="true">
      <div className="sk-tabs__tabs">
        {Array.from({ length: count }, (_, index) => (
          <div key={index} className="sk-tab" />
        ))}
      </div>
      {extra ? (
        <div className="sk-tabs__extra">
          <div className="sk-stat" />
          <div className="sk-stat" />
          <div className="sk-stat" />
        </div>
      ) : null}
    </div>
  )
}

/**
 * `Section` 标题行占位：真实是 `align-items: baseline` 的一行——左标题 + 说明，
 * 右操作区，高 28（无 extra 时 25）。此前用 16px 的单条，与真实差一档。
 */
function SectionHead({ extra = true }: { extra?: boolean }) {
  return (
    <div className="sk-section" aria-hidden="true">
      <div className="sk-section__text">
        <div className="sk-line sk-line--title" />
        <div className="sk-line sk-line--desc" />
      </div>
      {extra ? <div className="sk-line sk-line--btn" /> : null}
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

/**
 * 批量操作条：真实是 `.bulk-bar`（24px 小按钮 + 12px 下间距）。历史页在卡片与
 * 表格之间常驻这一行，骨架不画就会在替换时整张表上移 36px。
 */
function BulkBar() {
  return (
    <div className="sk-bulk" aria-hidden="true">
      <div className="sk-line" style={{ width: 168 }} />
      <div className="sk-bulk__actions">
        <div className="sk-line sk-line--btn-sm" />
        <div className="sk-line sk-line--btn-sm" />
      </div>
    </div>
  )
}

function CardBlock({ height = 160 }: { height?: number }) {
  return <div className="sk-card" style={{ height }} aria-hidden="true" />
}

/**
 * 工作台空闲态：`Section` 标题 + 输入区 + `Section` + 6 张预设卡 + `Section` +
 * 执行流程条 + 底部两张小卡（资料 / 最近任务）。
 *
 * 实测（1440×980）：标题行 28、输入区 304（输入框 88 + 两行选项各 46 + 操作行 34，
 * 内边距 20、间距 16）、预设卡 366×107 两行、流程条 62、底部卡 181。
 * 此前只画到预设卡就结束，底部整块（流程 + 双卡，约 300px）切换时直接长出来。
 */
function WorkspaceSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--workspace" aria-hidden="true">
      <SectionHead />
      <div className="sk-compose">
        <div className="sk-compose__input" />
        <div className="sk-compose__row">
          <div className="sk-line sk-line--label" />
          <div className="sk-segmented" />
          <div className="sk-line sk-line--chip" />
          <div className="sk-line sk-line--btn" />
        </div>
        <div className="sk-compose__row">
          <div className="sk-line sk-line--label" />
          <div className="sk-segmented sk-segmented--short" />
        </div>
        <div className="sk-compose__actions">
          <div className="sk-line sk-line--hint" />
          <div className="sk-line sk-line--btn sk-line--btn-lg" />
          <div className="sk-line sk-line--btn sk-line--btn-lg sk-line--btn-primary" />
        </div>
      </div>

      <SectionHead />
      <div className="sk-preset-grid">
        {Array.from({ length: 6 }, (_, index) => (
          <div key={index} className="sk-preset">
            <div className="sk-line sk-line--title" />
            <div className="sk-line sk-line--desc" />
            <div className="sk-preset__actions">
              <div className="sk-line sk-line--btn" />
              <div className="sk-line sk-line--btn" />
            </div>
          </div>
        ))}
      </div>

      <SectionHead extra={false} />
      <div className="sk-pipeline">
        {Array.from({ length: 6 }, (_, index) => (
          <div key={index} className="sk-pipeline__step" />
        ))}
      </div>

      <div className="sk-idle-grid">
        <div className="sk-panel sk-panel--small">
          <PanelHead height={38} gap={0} />
          <div className="sk-stat-strip">
            <div className="sk-stat-strip__item">
              <div className="sk-line sk-line--value" />
              <div className="sk-line sk-line--label" />
            </div>
            <div className="sk-stat-strip__item">
              <div className="sk-line sk-line--value" />
              <div className="sk-line sk-line--label" />
            </div>
          </div>
        </div>
        <div className="sk-panel sk-panel--small">
          <PanelHead height={38} gap={0} />
          <div className="sk-recent">
            {Array.from({ length: 4 }, (_, index) => (
              <div key={index} className="sk-recent__row">
                <div className="sk-dot" />
                <div className="sk-line sk-line--query" />
                <div className="sk-line sk-line--time" />
              </div>
            ))}
          </div>
        </div>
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

/**
 * 预设任务：标签栏（右端带三个状态胶囊）+ 一张卡片，网格在卡片**内部**。
 *
 * 实测（1440×980）：卡片内边距 20，网格 3 列 352×166、行距 16；
 * 卡片内是标题行 28 + 说明 20 + 标签 22 + 代码行 19 + meta 19，间距 8。
 * 此前把网格画在卡片外面、还多垫了一块 66px 的说明面板，整块错位。
 */
function PresetsSkeleton() {
  return (
    <div className="page-skeleton page-skeleton--presets" aria-hidden="true">
      <Tabs count={2} extra />
      <div className="sk-panel">
        <div className="sk-entity-grid">
          {Array.from({ length: 5 }, (_, index) => (
            <div key={index} className="sk-entity">
              <div className="sk-entity__head">
                <div className="sk-line sk-line--title" />
                <div className="sk-entity__icons">
                  <div className="sk-icon" />
                  <div className="sk-icon" />
                  <div className="sk-icon" />
                </div>
              </div>
              <div className="sk-line sk-line--desc" />
              <div className="sk-line sk-line--tag" />
              <div className="sk-line sk-line--code" />
              <div className="sk-line sk-line--meta" />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

/**
 * 历史任务：卡片里没有卡头，从上到下是批量操作条 → 表格 → 分页。
 *
 * 实测（1440×980）：卡片 741（body 内边距 20，操作条 40，表格 593，分页块 16+34+16）。
 * 这里此前画了一块 56px 的「卡片头」——真实卡片根本没有，而漏画的分页块（约 66）
 * 刚好把它抵消，所以整体高度一直是对的、内部却全是错位的。
 */
function HistorySkeleton() {
  return (
    <div className="page-skeleton page-skeleton--history" aria-hidden="true">
      <Tabs count={5} />
      <div className="sk-panel">
        <BulkBar />
        <Table rows={10} headH={43} rowH={55} />
        <div className="sk-pagination" aria-hidden="true">
          <div className="sk-pagination__item" />
          <div className="sk-pagination__item" />
          <div className="sk-pagination__item" />
        </div>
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
    <div className="page-skeleton page-skeleton--fallback" aria-hidden="true">
      <Tabs count={4} />
      <div className="sk-panel">
        <Table rows={4} />
      </div>
    </div>
  )
}

export default function PageSkeleton({ page }: PageSkeletonProps) {
  const Skeleton = page ? SKELETONS[page] : undefined
  const maxWidth = page ? PAGE_MAX_WIDTHS[page] : LAYOUT.pageMaxWidth
  // 必须套上与 PageContainer 相同的容器：真实页面限宽居中，骨架若不限宽，
  // 大屏下会贴左铺满，替换时整块向右跳。
  return (
    <div className="page-container" style={{ maxWidth }}>
      {Skeleton ? <Skeleton /> : <ListFallback />}
    </div>
  )
}
