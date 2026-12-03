import { useEffect, useState } from 'react'

/**
 * 运行中任务的「已用时」。
 *
 * 计时从任务运行状态里拆出来：Provider 只保存开始时间（`startedAt`），
 * 每秒递增的状态留在**读取它的叶子组件**里，避免任务运行时整个应用树
 * 每秒重渲染一次。
 *
 * 标签页在后台时跳过刷新，回到前台后立即对齐一次。
 */
export function useElapsedSeconds(startedAt: number | null, running: boolean): number {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!running || startedAt === null) return
    setNow(Date.now())
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'hidden') return
      setNow(Date.now())
    }, 1000)
    return () => window.clearInterval(timer)
  }, [running, startedAt])

  if (startedAt === null) return 0
  return Math.max(0, Math.floor((now - startedAt) / 1000))
}
