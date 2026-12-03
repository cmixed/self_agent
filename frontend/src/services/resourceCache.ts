interface CacheEntry<T> {
  value?: T
  at: number
  promise?: Promise<T>
}

const cache = new Map<string, CacheEntry<unknown>>()

/**
 * 轻量资源缓存：同一 key 的并发请求只发一次，TTL 内直接复用。
 *
 * 只用于列表类、可容忍短暂陈旧的数据（文档 / 类别 / 知识库）。写操作完成后
 * 调用 `invalidateResources()` 主动清空，短 TTL 作为漏网之鱼的兜底。
 */
export function cachedResource<T>(key: string, load: () => Promise<T>, ttlMs: number): Promise<T> {
  const existing = cache.get(key) as CacheEntry<T> | undefined
  if (existing?.value !== undefined && Date.now() - existing.at < ttlMs) {
    return Promise.resolve(existing.value)
  }
  if (existing?.promise) return existing.promise

  const entry: CacheEntry<T> = { at: existing?.at ?? 0 }
  entry.promise = load().then(
    (value) => {
      entry.value = value
      entry.at = Date.now()
      delete entry.promise
      if (cache.get(key) === entry) cache.set(key, entry)
      return value
    },
    (error: unknown) => {
      if (cache.get(key) === entry) cache.delete(key)
      throw error
    },
  )
  cache.set(key, entry)
  return entry.promise
}

/** 写操作后清空资源缓存；列表数据宁可多拉一次，也不长期读旧值。 */
export function invalidateResources(): void {
  cache.clear()
}
