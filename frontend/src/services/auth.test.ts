// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vite-plus/test'

import {
  clearSession,
  confirmBindEmail,
  fetchAuthConfig,
  fetchEmailLoginHint,
  forgetAccount,
  forgetAccountPassword,
  getAutoLogin,
  getToken,
  listSavedAccounts,
  login,
  loginWithEmailCode,
  register,
  rememberAccount,
  requestBindEmail,
  requestEmailLogin,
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

  it('记住账号同时记下预留邮箱，改绑后以最新成员信息为准', () => {
    rememberAccount('alice', { user: { ...member('爱丽丝'), email: 'alice@example.com' } })
    expect(listSavedAccounts()[0].email).toBe('alice@example.com')
    // 成员信息带回来了 null（已解绑）→ 清掉旧邮箱；没带成员信息（只记账号）→ 沿用旧值
    rememberAccount('alice', { password: 'pw' })
    expect(listSavedAccounts()[0].email).toBe('alice@example.com')
    rememberAccount('alice', { user: member('爱丽丝') })
    expect(listSavedAccounts()[0].email).toBeUndefined()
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
              email_code_enabled: true,
              min_password_length: 8,
            }),
          ),
      ),
    )
    expect(await fetchAuthConfig()).toEqual({
      registration_enabled: false,
      password_reset_enabled: true,
      email_code_enabled: true,
      min_password_length: 8,
    })
  })
})

describe('邮箱验证码登录与邮箱绑定', () => {
  it('验证码登录成功后写入令牌与用户缓存', async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ token: 'code-tok', expires_at: '', user: member('alice') }), {
          status: 200,
        }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const result = await loginWithEmailCode('alice@example.com', '123456')

    expect(result.token).toBe('code-tok')
    expect(localStorage.getItem(TOKEN_KEY)).toBe('code-tok')
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/email-login/confirm')
    expect(init.body).toBe(JSON.stringify({ email: 'alice@example.com', code: '123456' }))
  })

  it('按用户名查预留邮箱线索走公开接口，不附带令牌，未绑定返回 null', async () => {
    localStorage.setItem(TOKEN_KEY, 'stale')
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ email_hint: 'a***e@example.com' })))
      .mockResolvedValueOnce(new Response(JSON.stringify({ email_hint: null })))
    vi.stubGlobal('fetch', fetchMock)

    expect(await fetchEmailLoginHint('alice')).toBe('a***e@example.com')
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/email-login/hint')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ account: 'alice' }))
    expect(new Headers(init.headers).has('Authorization')).toBe(false)

    expect(await fetchEmailLoginHint('noemail')).toBeNull()
    const [, secondInit] = fetchMock.mock.calls[1] as unknown as [string, RequestInit]
    expect(secondInit.body).toBe(JSON.stringify({ account: 'noemail' }))
  })

  it('发送登录验证码走公开接口，带上账号与完整邮箱，不附带令牌', async () => {
    localStorage.setItem(TOKEN_KEY, 'stale')
    const fetchMock = vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            sent: true,
            email_hint: 'a***e@example.com',
            message: '验证码已发送至 a***e@example.com',
            retry_after: 0,
          }),
        ),
    )
    vi.stubGlobal('fetch', fetchMock)

    const result = await requestEmailLogin('alice@example.com', 'alice')

    expect(result.sent).toBe(true)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/email-login/request')
    expect(init.body).toBe(JSON.stringify({ email: 'alice@example.com', account: 'alice' }))
    expect(new Headers(init.headers).has('Authorization')).toBe(false)
  })

  it('不带账号时请求体只发邮箱（兼容旧调用）', async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(
          JSON.stringify({ sent: false, email_hint: null, message: 'x', retry_after: 0 }),
        ),
    )
    vi.stubGlobal('fetch', fetchMock)

    await requestEmailLogin('alice@example.com')

    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(init.body).toBe(JSON.stringify({ email: 'alice@example.com' }))
  })

  it('绑定邮箱发码带上令牌与当前密码', async () => {
    localStorage.setItem(TOKEN_KEY, 'tok')
    const fetchMock = vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            sent: true,
            email_hint: 'n***w@example.com',
            message: '验证码已发送至 n***w@example.com',
            retry_after: 0,
          }),
        ),
    )
    vi.stubGlobal('fetch', fetchMock)

    await requestBindEmail('new@example.com', 'current-pw')

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/email/request')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(
      JSON.stringify({ email: 'new@example.com', current_password: 'current-pw' }),
    )
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer tok')
  })

  it('确认绑定后返回成员并刷新本地缓存', async () => {
    localStorage.setItem(TOKEN_KEY, 'tok')
    const updated = { ...member('alice'), email: 'new@example.com' }
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(updated), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await confirmBindEmail('new@example.com', '654321')

    expect(result.email).toBe('new@example.com')
    expect(JSON.parse(localStorage.getItem(USER_KEY) ?? '{}')).toMatchObject({
      email: 'new@example.com',
    })
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/email/confirm')
    expect(init.body).toBe(JSON.stringify({ email: 'new@example.com', code: '654321' }))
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
