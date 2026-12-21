import { prefetchPage } from '../pages/preload'
import { scheduleIdle } from '../utils/idle'
import { SOLO_HIDDEN_PAGES } from '../state/nav'
import type { PageKey } from '../state/nav'
import { listCategories, listDocuments, listKnowledgeBases } from './api'

/** 最可能被点开的三个页面：先预热。 */
const PRIORITY_PAGES: PageKey[] = ['knowledge', 'presets', 'history']
/** 其余页面：等首屏完全稳定后再预热，避免和首屏数据抢带宽。 */
const REST_PAGES: PageKey[] = ['skills', 'memory', 'team', 'integrations', 'providers', 'settings']

async function prefetchCommonResources(): Promise<void> {
  // 失败静默：预取只是加速，真正进入页面时还会再请求一次
  await Promise.allSettled([listCategories(), listDocuments(), listKnowledgeBases()])
}

/**
 * 登录后的空闲预取：
 *
 * 1. 先预热高概率页面 chunk 与公共列表数据；
 * 2. 再预热其余页面 chunk；
 * 3. 由 `scheduleIdle` 统一处理 saveData / 2G / 页面隐藏。
 */
export function prefetchAfterBoot(soloMode = false): () => void {
  const restPages = soloMode
    ? REST_PAGES.filter((key) => !SOLO_HIDDEN_PAGES.includes(key))
    : REST_PAGES
  const cancels = [
    scheduleIdle(() => {
      PRIORITY_PAGES.forEach(prefetchPage)
      void prefetchCommonResources()
    }, 2000),
    scheduleIdle(() => {
      restPages.forEach(prefetchPage)
    }, 6500),
  ]
  return () => cancels.forEach((cancel) => cancel())
}
