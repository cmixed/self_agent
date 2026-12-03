import { useEffect } from 'react'

import { usePageActive } from '../components/PageActivity'

/**
 * 订阅顶栏的全局刷新事件。
 *
 * 顶栏「刷新」按钮对所有数据页通用，固定在右上角；各页面通过本钩子
 * 注册自己的 refresh，避免每页各放一个按钮导致样式与位置不统一。
 *
 * 页面常驻后，只有当前活跃页面响应：否则一次刷新会把所有访问过的页面
 * 都重拉一遍（既慢又没有必要）。
 */
export function usePageRefresh(refresh: () => void | Promise<void>) {
  const active = usePageActive()

  useEffect(() => {
    if (!active) return
    const handler = () => {
      void refresh()
    }
    window.addEventListener('app:refresh', handler)
    return () => window.removeEventListener('app:refresh', handler)
  }, [active, refresh])
}
