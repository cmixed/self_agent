import { useEffect, useState } from 'react'

import { listPresets } from '../services/api'
import type { PresetInfo } from '../types/api'

/**
 * 工作台预设任务。
 *
 * 两个体验要点：
 * 1. 预设是**独立请求**（3-12ms），不与文档列表等慢接口绑在一起——
 *    否则会被最慢的那个拖住，出现「先空、再闪」；
 * 2. 进程内缓存 + stale-while-revalidate：来回切换页面时立即渲染上次结果，
 *    后台再刷新，不重复出现骨架屏。
 *
 * 页面常驻后工作台不会再重新挂载，所以预设页的增删改必须通过订阅通知到这里，
 * 否则回到工作台看到的还是旧列表。
 */
let cachedPresets: PresetInfo[] | null = null
const listeners = new Set<() => void>()

/** 预设页增删改/排序后同步缓存，返回工作台时顺序立即生效。 */
export function setCachedPresets(presets: PresetInfo[]): void {
  cachedPresets = presets
  listeners.forEach((listener) => listener())
}

export function usePresets() {
  const [presets, setPresets] = useState<PresetInfo[]>(cachedPresets ?? [])
  const [loaded, setLoaded] = useState(cachedPresets !== null)

  // 其它页面改了预设：直接套用缓存，不重新请求
  useEffect(() => {
    const handler = () => {
      if (cachedPresets !== null) {
        setPresets(cachedPresets)
        setLoaded(true)
      }
    }
    listeners.add(handler)
    return () => {
      listeners.delete(handler)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    listPresets()
      .then((data) => {
        if (cancelled) return
        setCachedPresets(data.presets)
        setLoaded(true)
      })
      .catch(() => {
        // 失败时保留已有缓存内容；没有缓存则落到空态，不长时间停在骨架屏
        if (!cancelled) setLoaded(true)
      })
    return () => {
      cancelled = true
    }
  }, [])

  return { presets, loaded }
}
