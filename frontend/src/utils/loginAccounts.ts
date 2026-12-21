import type { SavedAccount } from '../services/auth'
import { isValidEmail, maskEmail } from './email'

/** 账号下拉列表的纯逻辑：过滤、上下移动、显示文案、预留邮箱线索。 */

export function filterSavedAccounts(accounts: SavedAccount[], query: string): SavedAccount[] {
  const needle = query.trim().toLowerCase()
  if (!needle) return accounts
  return accounts.filter(
    (item) =>
      item.account.toLowerCase().includes(needle) ||
      (item.display_name ?? '').toLowerCase().includes(needle),
  )
}

/**
 * 本机已保存账号里「预留邮箱」的线索（最近登录的那个优先）。
 *
 * 只在本机找：服务端不会向未登录的请求回显任何账号的邮箱（防枚举）。账号本身
 * 就是邮箱（曾用验证码登录）时，旧记录没有 `email` 字段也能兜底取到。
 */
export function reservedEmailOf(accounts: SavedAccount[]): string | undefined {
  for (const item of accounts) {
    if (item.email && isValidEmail(item.email)) return item.email
    if (isValidEmail(item.account)) return item.account
  }
  return undefined
}

/**
 * 验证码登录页要展示的「预留邮箱」脱敏线索：以服务端返回的为准（换设备也看得到），
 * 服务端没给（未绑定或读取失败）时退回本机已保存账号的预留邮箱掩码。
 */
export function resolveReservedHints(serverHints: string[], localEmail?: string): string[] {
  if (serverHints.length > 0) return serverHints
  return localEmail ? [maskEmail(localEmail)] : []
}

/** 上下键移动高亮项：越界时从头 / 从尾绕回；空列表返回 -1。 */
export function stepAccountIndex(current: number, delta: 1 | -1, length: number): number {
  if (length <= 0) return -1
  if (current < 0 || current >= length) return delta === 1 ? 0 : length - 1
  return (current + delta + length) % length
}

export function accountLabel(item: SavedAccount): string {
  return item.display_name && item.display_name !== item.account
    ? `${item.display_name} · ${item.account}`
    : item.account
}
