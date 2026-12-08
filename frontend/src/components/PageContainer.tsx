import type { ReactNode } from 'react'
import { useLayoutEffect, useState } from 'react'
import { createPortal } from 'react-dom'

import { LAYOUT } from '../theme/config'
import { usePageActive } from './PageActivity'

interface PageContainerProps {
  /**
   * 页面元信息保留在调用处，供后续统一读取；
   * 标题与说明已上移到顶栏，此处不再渲染（见 App.tsx PAGE_META）。
   */
  title: string
  eyebrow?: string
  description?: ReactNode
  /** 当前页操作区：portal 到底部 dock 的「当前页操作」段（§17 导航分层） */
  extra?: ReactNode
  maxWidth?: number
  children: ReactNode
}

/**
 * 统一页面容器：内容区 + 当前页操作。
 * 板块标题 / 说明由顶栏统一展示；extra 按钮通过 portal 挂到底部 dock，
 * 避免各页面各自摆放、样式漂移。搜索不进 dock，见 §17。
 *
 * 两个与布局稳定性有关的细节：
 * - 用 `useLayoutEffect` 找 dock 槽位：在浏览器绘制前完成 portal，
 *   不会出现「按钮先画在内容区、下一帧再飞到底部」的跳动；
 * - 只有当前活跃页面才挂操作区：页面改为常驻后，隐藏页面不能继续往
 *   同一个 dock 槽位里塞按钮。
 */
export default function PageContainer({
  extra,
  maxWidth = LAYOUT.pageMaxWidth,
  children,
}: PageContainerProps) {
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  const active = usePageActive()

  useLayoutEffect(() => {
    setSlot(document.querySelector<HTMLElement>('[data-page-actions-slot]'))
  }, [])

  const actions = extra ? <div className="page-actions__inner">{extra}</div> : null

  return (
    <div className="page-container" style={{ maxWidth }}>
      {actions && active && slot ? createPortal(actions, slot) : null}
      <div className="page-body">{children}</div>
    </div>
  )
}
