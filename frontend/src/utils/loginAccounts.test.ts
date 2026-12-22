import { describe, expect, it } from 'vite-plus/test'

import type { SavedAccount } from '../services/auth'
import {
  accountLabel,
  filterSavedAccounts,
  localReservedHint,
  stepAccountIndex,
} from './loginAccounts'

function account(name: string, extra: Partial<SavedAccount> = {}): SavedAccount {
  return {
    account: name,
    last_login_at: '2026-12-19T12:00:00.000Z',
    ...extra,
  }
}

describe('已保存账号列表逻辑', () => {
  it('空查询返回全部账号，保持最近登录顺序', () => {
    const list = [account('bob'), account('alice')]
    expect(filterSavedAccounts(list, '').map((item) => item.account)).toEqual(['bob', 'alice'])
    expect(filterSavedAccounts(list, '   ')).toHaveLength(2)
  })

  it('按账号与昵称忽略大小写过滤', () => {
    const list = [
      account('alice', { display_name: '爱丽丝' }),
      account('bob', { display_name: '鲍勃' }),
    ]
    expect(filterSavedAccounts(list, 'ALI').map((item) => item.account)).toEqual(['alice'])
    expect(filterSavedAccounts(list, '鲍').map((item) => item.account)).toEqual(['bob'])
  })

  it('上下键循环移动，空列表返回 -1', () => {
    expect(stepAccountIndex(0, 1, 3)).toBe(1)
    expect(stepAccountIndex(2, 1, 3)).toBe(0)
    expect(stepAccountIndex(0, -1, 3)).toBe(2)
    expect(stepAccountIndex(-1, 1, 3)).toBe(0)
    expect(stepAccountIndex(-1, -1, 3)).toBe(2)
    expect(stepAccountIndex(0, 1, 0)).toBe(-1)
  })

  it('账号标签优先展示昵称，昵称与账号相同则只显示账号', () => {
    expect(accountLabel(account('alice', { display_name: '爱丽丝' }))).toBe('爱丽丝 · alice')
    expect(accountLabel(account('alice', { display_name: 'alice' }))).toBe('alice')
    expect(accountLabel(account('alice'))).toBe('alice')
  })

  it('本机兜底的预留邮箱线索按用户名或邮箱匹配，命中后返回掩码', () => {
    const accounts = [
      account('bob', { email: 'bob@example.com' }),
      account('alice', { email: 'alice@example.com' }),
    ]
    expect(localReservedHint(accounts, 'alice')).toBe('a***e@example.com')
    expect(localReservedHint(accounts, 'ALICE')).toBe('a***e@example.com')
    expect(localReservedHint(accounts, 'alice@example.com')).toBe('a***e@example.com')
    // 未保存的账号但本身就是合法邮箱：直接按邮箱算
    expect(localReservedHint(accounts, 'carol@example.com')).toBe('c***l@example.com')
    expect(localReservedHint(accounts, 'bob')).toBe('b***b@example.com')
    // 找不到 / 未绑定邮箱 / 非法值 / 空账号 → null
    expect(localReservedHint(accounts, 'nobody')).toBeNull()
    expect(localReservedHint([account('dave')], 'dave')).toBeNull()
    expect(localReservedHint([account('dave', { email: 'not-an-email' })], 'dave')).toBeNull()
    expect(localReservedHint(accounts, '   ')).toBeNull()
    expect(localReservedHint([], '')).toBeNull()
  })
})
