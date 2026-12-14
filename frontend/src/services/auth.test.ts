// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vite-plus/test'

import {
  clearSession,
  forgetAccount,
  getAutoLogin,
  getToken,
  listSavedAccounts,
  login,
  rememberAccount,
  setAutoLogin,
} from './auth'

const TOKEN_KEY = 'kb-agent.auth.token'
const USER_KEY = 'kb-agent.auth.user'

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  vi.restoreAllMocks()
})

function member(name: string) {
  return {
    user_id: 'u1testuser',
    username: name,
    display_name: name,
    email: null,
    role: 'admin',
    status: 'active',
    created_at: '2026-12-13T12:00:00+00:00',
    last_login_at: null,
  }
}

describe('已保存的账号', () => {
  it('记住密码时存账号与密码，最近登录排最前', () => {
    rememberAccount('alice', { password: 'pw-alice', user: member('爱丽丝') })
    rememberAccount('bob', { password: 'pw-bob' })

    const accounts = listSavedAccounts()
    expect(accounts.map((item) => item.account)).toEqual(['bob', 'alice'])
    expect(accounts[0].password).toBe('pw-bob')
    expect(accounts[1].display_name).toBe('爱丽丝')
  })

  it('同账号重复记住不会堆两条，按账号名忽略大小写', () => {
    rememberAccount('Alice', { password: 'pw-1' })
    rememberAccount('alice', { password: 'pw-2' })

    expect(listSavedAccounts()).toHaveLength(1)
    expect(listSavedAccounts()[0].password).toBe('pw-2')
  })

  it('取消「记住密码」时把旧密码一起清掉，只留账号名', () => {
    rememberAccount('alice', { password: 'pw-1', user: member('爱丽丝') })
    rememberAccount('alice', { user: member('爱丽丝') })

    const [saved] = listSavedAccounts()
    expect(saved.account).toBe('alice')
    expect(saved.password).toBeUndefined()
    expect(saved.display_name).toBe('爱丽丝')
  })

  it('最多保留 5 个账号', () => {
    for (const name of ['a', 'b', 'c', 'd', 'e', 'f']) rememberAccount(name)
    expect(listSavedAccounts()).toHaveLength(5)
    expect(listSavedAccounts()[0].account).toBe('f')
  })

  it('移除账号只动本地记录', () => {
    rememberAccount('alice', { password: 'pw' })
    rememberAccount('bob')
    forgetAccount('ALICE')

    expect(listSavedAccounts().map((item) => item.account)).toEqual(['bob'])
  })
})

describe('自动登录', () => {
  it('默认开启，令牌写在 localStorage', async () => {
    expect(getAutoLogin()).toBe(true)
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ token: 'tok', expires_at: '', user: member('alice') })),
      ),
    )

    await login('alice', 'pw')

    expect(localStorage.getItem(TOKEN_KEY)).toBe('tok')
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull()
  })

  it('关闭自动登录后令牌移到 sessionStorage：关浏览器即失效', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ token: 'tok', expires_at: '', user: member('alice') })),
      ),
    )
    await login('alice', 'pw', { autoLogin: false })

    expect(localStorage.getItem(TOKEN_KEY)).toBeNull()
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('tok')
    expect(getToken()).toBe('tok')
    expect(getAutoLogin()).toBe(false)
  })

  it('登录后切换开关会立刻搬运令牌，无需重新登录', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ token: 'tok', expires_at: '', user: member('alice') })),
      ),
    )
    await login('alice', 'pw', { autoLogin: true })

    setAutoLogin(false)
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('tok')
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull()

    setAutoLogin(true)
    expect(localStorage.getItem(TOKEN_KEY)).toBe('tok')
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull()
  })

  it('退出登录会清掉两处存储与用户缓存，但保留已保存的账号', async () => {
    rememberAccount('alice', { password: 'pw' })
    localStorage.setItem(TOKEN_KEY, 'tok')
    sessionStorage.setItem(TOKEN_KEY, 'tok')
    localStorage.setItem(USER_KEY, JSON.stringify(member('alice')))

    clearSession()

    expect(getToken()).toBe('')
    expect(localStorage.getItem(USER_KEY)).toBeNull()
    expect(listSavedAccounts()).toHaveLength(1)
  })
})
