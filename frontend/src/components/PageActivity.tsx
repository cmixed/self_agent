import { createContext, useContext, useEffect, useRef } from 'react'
import type { ReactNode } from 'react'

/**
 * 页面活跃态。
 *
 * 页面改为「访问后常驻」后，切走只是隐藏而不是卸载；页面无法再靠 mount / unmount
 * 判断自己是否在前台。这里由应用外壳显式下发：
 *
 * - `active=true`：当前板块（叠加视图不算离开页面，仍视为活跃）；
 * - `active=false`：已访问过、但被隐藏的页面。
 *
 * 默认值是 true：未包一层时行为与旧版一致（挂载即可用），也让组件测试无需改夹具。
 */
const PageActivityContext = createContext(true)

export function PageActivity({ active, children }: { active: boolean; children: ReactNode }) {
  return <PageActivityContext.Provider value={active}>{children}</PageActivityContext.Provider>
}

export function usePageActive(): boolean {
  return useContext(PageActivityContext)
}

/**
 * 页面「再次回到前台」时执行回调（首次挂载不触发，由页面自己的初始化逻辑负责）。
 *
 * 常驻页面的数据不会因为切走再回来后自动重新拉取，用它做一次静默刷新：
 * 不显示骨架、不重置已有内容，只在后台补一次最新数据。
 */
export function usePageActivated(callback: () => void): void {
  const active = usePageActive()
  const callbackRef = useRef(callback)
  callbackRef.current = callback
  const mountedRef = useRef(false)

  useEffect(() => {
    if (!active) return
    if (!mountedRef.current) {
      mountedRef.current = true
      return
    }
    callbackRef.current()
  }, [active])
}
