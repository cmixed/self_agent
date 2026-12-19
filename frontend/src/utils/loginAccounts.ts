import type { SavedAccount } from '../services/auth'

/** 账号下拉列表的纯逻辑：过滤、上下移动、显示文案。 */

export function filterSavedAccounts(accounts: SavedAccount[], query: string): SavedAccount[] {
  const needle = query.trim().toLowerCase()
  if (!needle) return accounts
  return accounts.filter(
    (item) =>
      item.account.toLowerCase().includes(needle) ||
      (item.display_name ?? '').toLowerCase().includes(needle),
  )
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
