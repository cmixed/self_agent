import type { PageKey } from '../state/nav'

/** 页面懒加载入口。集中在这里，供路由、侧栏、顶栏和全局搜索共用。 */
export const PAGE_IMPORTS: Record<PageKey, () => Promise<unknown>> = {
  workspace: () => import('./Task'),
  knowledge: () => import('./KnowledgeBase'),
  presets: () => import('./Presets'),
  history: () => import('./History'),
  skills: () => import('./Skills'),
  memory: () => import('./Memory'),
  team: () => import('./Members'),
  integrations: () => import('./Integrations'),
  providers: () => import('./Providers'),
  settings: () => import('./Settings'),
}

/** 叠加视图：详情 / 阅读器通常比页面 chunk 更大，按意图预热。 */
export const OVERLAY_IMPORTS = {
  task: () => import('../components/TaskDetailView'),
  document: () => import('../components/DocumentView'),
  skill: () => import('../components/SkillView'),
} as const

export type OverlayKind = keyof typeof OVERLAY_IMPORTS

/** 预热目标页 chunk；失败不处理，点击时 React.lazy 会再试一次。 */
export function prefetchPage(key: PageKey): void {
  void PAGE_IMPORTS[key]().catch(() => {
    // 预取失败不影响正常导航
  })
}

/** 预热叠加视图 chunk；失败不处理，真正打开时再加载。 */
export function prefetchOverlay(kind: OverlayKind): void {
  void OVERLAY_IMPORTS[kind]().catch(() => {
    // 预取失败不影响正常打开
  })
}
