interface NetworkInformationLike {
  saveData?: boolean
  effectiveType?: string
}

type IdleWindow = Window & {
  requestIdleCallback?: (callback: () => void, options?: { timeout: number }) => number
  cancelIdleCallback?: (id: number) => void
}

/**
 * 在浏览器空闲时执行一次预取。
 *
 * - 页面隐藏、`saveData` 或 2G 网络不预取，避免抢首屏带宽；
 * - 优先用 `requestIdleCallback`，不支持时退化为定时器；
 * - 返回清理函数，组件卸载时取消。
 */
export function scheduleIdle(task: () => void, timeout = 2000): () => void {
  if (typeof window === 'undefined') return () => {}

  const connection = (navigator as Navigator & { connection?: NetworkInformationLike }).connection
  if (connection?.saveData) return () => {}
  if (connection?.effectiveType && /(^|-)2g$/.test(connection.effectiveType)) return () => {}

  const run = () => {
    if (document.visibilityState === 'visible') task()
  }
  const idleWindow = window as IdleWindow
  if (typeof idleWindow.requestIdleCallback === 'function') {
    const id = idleWindow.requestIdleCallback(run, { timeout })
    return () => idleWindow.cancelIdleCallback?.(id)
  }

  const id = window.setTimeout(run, timeout)
  return () => window.clearTimeout(id)
}
