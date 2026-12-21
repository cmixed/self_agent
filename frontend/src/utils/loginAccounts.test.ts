import { describe, expect, it } from 'vite-plus/test'

import type { SavedAccount } from '../services/auth'
import {
  accountLabel,
  filterSavedAccounts,
  reservedEmailOf,
  resolveReservedHints,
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

  it('预留邮箱取最近登录的已保存账号，账号本身是邮箱时旧记录也能兜底', () => {
    expect(reservedEmailOf([])).toBeUndefined()
    expect(reservedEmailOf([account('alice'), account('bob')])).toBeUndefined()
    expect(
      reservedEmailOf([
        account('bob', { email: 'bob@example.com' }),
        account('alice', { email: 'alice@example.com' }),
      ]),
    ).toBe('bob@example.com')
    // 曾用验证码登录：账号字段就是邮箱，没有 email 字段也能取到
    expect(reservedEmailOf([account('alice'), account('carol@example.com')])).toBe(
      'carol@example.com',
    )
    // 非法邮箱值忽略
    expect(reservedEmailOf([account('dave', { email: 'not-an-email' })])).toBeUndefined()
  })

  it('预留邮箱线索优先用服务端掩码，服务端为空时退回本机邮箱掩码', () => {
    expect(resolveReservedHints(['a***e@example.com'])).toEqual(['a***e@example.com'])
    expect(resolveReservedHints(['a***e@example.com'], 'alice@example.com')).toEqual([
      'a***e@example.com',
    ])
    expect(resolveReservedHints([], 'alice@example.com')).toEqual(['a***e@example.com'])
    expect(resolveReservedHints([])).toEqual([])
  })
})
