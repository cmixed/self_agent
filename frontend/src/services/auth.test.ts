// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vite-plus/test'

import {
  clearSession,
  fetchAuthConfig,
  forgetAccount,
  forgetAccountPassword,
  getAutoLogin,
  getToken,
  listSavedAccounts,
  login,
  register,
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

  it('密码重置后只清掉保存的旧密码，账号顺序不变', () => {
    rememberAccount('alice', { password: 'pw' })
    rememberAccount('bob', { password: 'pw-bob' })
    forgetAccountPassword('ALICE')

    const accounts = listSavedAccounts()
    expect(accounts.map((item) => item.account)).toEqual(['bob', 'alice'])
    expect(accounts[0].password).toBe('pw-bob')
    expect(accounts[1].password).toBeUndefined()
  })
})

describe('注册与认证配置', () => {
  it('注册成功后写入令牌与用户缓存', async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(
          JSON.stringify({ token: 'reg-tok', expires_at: '', user: member('zhangsan') }),
          { status: 201 },
        ),
    )
    vi.stubGlobal('fetch', fetchMock)

    const result = await register({ username: 'zhangsan', password: 'password1' })

    expect(result.user.username).toBe('zhangsan')
    expect(localStorage.getItem(TOKEN_KEY)).toBe('reg-tok')
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(init.body).toBe(JSON.stringify({ username: 'zhangsan', password: 'password1' }))
  })

  it('读取认证能力开关', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(
            JSON.stringify({
              registration_enabled: false,
              password_reset_enabled: true,
              min_password_length: 8,
            }),
          ),
      ),
    )
    expect(await fetchAuthConfig()).toEqual({
      registration_enabled: false,
      password_reset_enabled: true,
      min_password_length: 8,
    })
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
