import type { ReactNode } from 'react'

import { useShortcut } from '../state/shortcuts'
import { usePageActive } from './PageActivity'

export interface PageTabItem {
  key: string
  label: ReactNode
}

interface PageTabsProps {
  /** 无障碍标签 */
  label: string
  items: PageTabItem[]
  activeKey: string
  onChange: (key: string) => void
  /** 右端状态胶囊 / 操作区 */
  extra?: ReactNode
  /**
   * 附加到胶囊条的类名。分区较多的页面（如团队 8 块）用它开启窄屏密度规则，
   * 不影响其它页面。
   */
  className?: string
}

/** 为第 N 个标签注册数字键；每个实例只调用一次 hook，标签数量变化也不会破坏 hook 顺序。 */
function TabShortcut({ index, onTrigger }: { index: number; onTrigger: () => void }) {
  useShortcut(`tab:${index + 1}`, onTrigger)
  return null
}

/**
 * 内容区顶部的页面分区标签栏（胶囊条）：横跨内容区，标签均分宽度，右端可挂状态胶囊。
 * 任务历史 / 预设任务 / 长期记忆 / 技能 / 知识库 / 团队 / 设置统一使用，
 * 不再把分区标签放进底部 dock（§17 导航分层）。
 */
export default function PageTabs({
  label,
  items,
  activeKey,
  onChange,
  extra,
  className,
}: PageTabsProps) {
  const active = usePageActive()

  return (
    <div className={`tabbar${className ? ` ${className}` : ''}`} role="tablist" aria-label={label}>
      {/* 数字键 1-9 对应从左到右的标签；只有当前页面注册，隐藏页面不能抢占 */}
      {active
        ? items
            .slice(0, 9)
            .map((item, index) => (
              <TabShortcut key={item.key} index={index} onTrigger={() => onChange(item.key)} />
            ))
        : null}
      <div className="tabbar__tabs">
        {items.map((item, index) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={activeKey === item.key}
            aria-keyshortcuts={index < 9 ? String(index + 1) : undefined}
            className={`tabbar__item${activeKey === item.key ? ' is-active' : ''}`}
            onClick={() => onChange(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>
      {extra ? <div className="tabbar__extra">{extra}</div> : null}
    </div>
  )
}
