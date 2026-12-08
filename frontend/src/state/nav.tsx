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
