import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

export const PAGES = [
  'workspace',
  'knowledge',
  'presets',
  'history',
  'skills',
  'memory',
  'team',
  'integrations',
  'providers',
  'settings',
] as const
export type PageKey = (typeof PAGES)[number]

/**
 * 仅管理员可见的页面。侧栏、顶栏切换器、全局搜索与 G 序列键都按这份清单过滤，
 * 避免「加了一个新管理员页、却漏掉某个入口」——后端仍会逐个端点二次校验。
 */
export const ADMIN_ONLY_PAGES: PageKey[] = ['team', 'integrations']

/**
 * 单人模式下隐藏的页面入口：团队管理与接入与自动化都属于团队协作面
 * （成员、分组、共享审批，以及面向团队操作的密钥 / MCP 令牌 / AI 助理）。
 * 只过滤界面入口，页面与接口本身不动，关闭单人模式即恢复。
 */
export const SOLO_HIDDEN_PAGES: PageKey[] = ['team', 'integrations']

/** 页面是否对当前用户与模式可见：侧栏、顶栏切换器、全局搜索、快捷键共用同一判据。 */
export function isPageVisible(key: PageKey, isAdmin: boolean, soloMode: boolean): boolean {
  if (ADMIN_ONLY_PAGES.includes(key) && !isAdmin) return false
  if (SOLO_HIDDEN_PAGES.includes(key) && soloMode) return false
  return true
}

interface NavValue {
  page: PageKey
  navigate: (page: PageKey) => void
}

const NavContext = createContext<NavValue | null>(null)

/** 页面导航（当前为轻量本地状态，不引入路由依赖）。 */
export function NavProvider({ children }: { children: ReactNode }) {
  const [page, setPage] = useState<PageKey>('workspace')
  const navigate = useCallback((next: PageKey) => setPage(next), [])
  const value = useMemo<NavValue>(() => ({ page, navigate }), [page, navigate])
  return <NavContext.Provider value={value}>{children}</NavContext.Provider>
}

export function useNav(): NavValue {
  const context = useContext(NavContext)
  if (context === null) {
    throw new Error('useNav 必须在 NavProvider 内部使用')
  }
  return context
}
