/**
 * 客户端键值存储适配。
 *
 * Web 由 localStorage / sessionStorage 实现；隐私模式、配额不足或存储不可用时
 * 退回进程内内存（本次会话仍可用，刷新即失）。其它端（Flutter 等）的语义对应
 * 关系见 `docs/client-contract.md`：敏感令牌应落安全存储，而不是普通偏好存储。
 */

export interface KeyValueStorage {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
}

export interface ClientStorage {
  /** 持久存储：跨重启保留（令牌、账号缓存、用户偏好） */
  persistent: KeyValueStorage
  /** 会话存储：仅当前进程 / 浏览器会话有效（不自动登录时的令牌） */
  session: KeyValueStorage
}

export function createMemoryStorage(): KeyValueStorage {
  const values = new Map<string, string>()
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => {
      values.set(key, value)
    },
    removeItem: (key) => {
      values.delete(key)
    },
  }
}

/**
 * 把 Web Storage 包成不会抛错的 KeyValueStorage。
 *
 * 读取时优先真实存储，取不到再查内存兜底（例如上一次写入因配额失败只进了内存）；
 * 写入失败时改存内存，调用方无需各自 try/catch。
 */
export function createBrowserStorage(read: () => Storage): KeyValueStorage {
  const fallback = createMemoryStorage()
  // 写入失败时真实存储里可能还留着旧值；这些键必须优先读内存，避免读到过期值
  const shadowed = new Set<string>()
  return {
    getItem(key) {
      if (shadowed.has(key)) return fallback.getItem(key)
      try {
        const value = read().getItem(key)
        if (value !== null) return value
      } catch {
        // 存储不可用：走内存兜底
      }
      return fallback.getItem(key)
    },
    setItem(key, value) {
      try {
        read().setItem(key, value)
        fallback.removeItem(key)
        shadowed.delete(key)
      } catch {
        fallback.setItem(key, value)
        shadowed.add(key)
      }
    },
    removeItem(key) {
      try {
        read().removeItem(key)
      } catch {
        // 忽略：下面仍清理内存兜底
      }
      fallback.removeItem(key)
      shadowed.delete(key)
    },
  }
}

export const clientStorage: ClientStorage = {
  persistent: createBrowserStorage(() => globalThis.localStorage),
  session: createBrowserStorage(() => globalThis.sessionStorage),
}
