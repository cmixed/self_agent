/**
 * 客户端运行配置（与平台无关）。
 *
 * Web 默认使用同源 `/api`（开发时由 Vite 代理、容器由 nginx 反代）；
 * 其它端（Flutter / 桌面壳 / 独立部署）可以在启动时把 API 指到远端地址。
 * 这里不读取 window、DOM 或 React，方便在 Node 单测与其它运行时复用。
 */

export const DEFAULT_API_BASE = '/api'

let apiBase = DEFAULT_API_BASE

/** 设置 API 前缀；末尾多余的 `/` 会被去掉。 */
export function configureApiBase(base: string): void {
  const normalized = base.trim().replace(/\/+$/, '')
  if (!normalized) {
    throw new Error('API base 不能为空')
  }
  apiBase = normalized
}

export function getApiBase(): string {
  return apiBase
}

/** 把以 `/` 开头的接口路径拼成完整地址。 */
export function apiUrl(path: string): string {
  if (!path.startsWith('/')) {
    throw new Error(`接口路径必须以 / 开头：${path}`)
  }
  return `${apiBase}${path}`
}

/** 测试 / 重新初始化用：恢复默认同源前缀。 */
export function resetApiBase(): void {
  apiBase = DEFAULT_API_BASE
}
