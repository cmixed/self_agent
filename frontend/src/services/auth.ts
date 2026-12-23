/**
 * 登录态与成员管理客户端。
 *
 * - 令牌走客户端存储适配（Web 为 localStorage / sessionStorage），所有请求自动带
 *   Authorization: Bearer。
 * - 401 时清除令牌并通知外壳回到登录页（避免各处重复处理）。
 * - 不依赖 api.ts，避免循环引用（API 前缀统一来自 client/config）。
 */

import { apiUrl } from '../client/config'
import { clientStorage } from '../client/storage'
import { invalidateResources } from './resourceCache'

const TOKEN_KEY = 'kb-agent.auth.token'
const USER_KEY = 'kb-agent.auth.user'
const ACCOUNTS_KEY = 'kb-agent.auth.accounts'
const AUTO_LOGIN_KEY = 'kb-agent.auth.auto_login'
/** 登录页最多保留几个「已保存的账号」 */
const MAX_SAVED_ACCOUNTS = 5

/**
 * 登录页本地保存的账号。
 *
 * `password` 只在勾了「记住密码」时存在，**明文存在本机持久存储（Web 为
 * localStorage）**——这是本地便利而不是安全机制：同机、同浏览器配置文件的
 * 任何人都读得到。不勾就只记账号名，密码永远不落盘。
 */
export interface SavedAccount {
  account: string
  display_name?: string
  /** 账号预留的邮箱（来自最近一次登录的成员信息），登录页据此展示脱敏线索 */
  email?: string
  password?: string
  last_login_at: string
}

export interface Member {
  user_id: string
  username: string | null
  display_name: string
  email: string | null
  role: string
  status: string
  created_at: string
  last_login_at: string | null
  /** 头像文件名；null = 没上传过（界面回退到昵称首字） */
  avatar?: string | null
}

export interface LoginResponse {
  token: string
  expires_at: string
  user: Member
}

export interface EmailCodeResponse {
  sent: boolean
  email_hint: string | null
  message: string
  /** 冷却期内重复请求时还需等待的秒数；0 表示无需等待 */
  retry_after: number
}

export interface AuthConfig {
  registration_enabled: boolean
  password_reset_enabled: boolean
  /** 邮件服务是否可用：验证码登录 / 绑定邮箱 / 找回密码共用同一 SMTP 配置 */
  email_code_enabled: boolean
  min_password_length: number
}

export interface RegisterPayload {
  username: string
  display_name?: string
  email?: string
  password: string
}

let unauthorizedHandler: (() => void) | null = null

/** 外壳注册：令牌失效时回到登录页。 */
export function onUnauthorized(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

function readStored(key: string): string {
  return clientStorage.persistent.getItem(key) ?? clientStorage.session.getItem(key) ?? ''
}

/**
 * 令牌可能在持久存储（自动登录）或会话存储（仅本次会话）。
 * 读取时两处都看，写入时按「自动登录」开关决定放哪——关闭自动登录
 * 等于让令牌随本次会话一起消失。
 */
export function getToken(): string {
  return readStored(TOKEN_KEY)
}

/** 是否自动登录（默认开启，与改动之前的行为一致）。 */
export function getAutoLogin(): boolean {
  return clientStorage.persistent.getItem(AUTO_LOGIN_KEY) !== 'off'
}

function writeToken(token: string, autoLogin: boolean): void {
  if (autoLogin) {
    clientStorage.session.removeItem(TOKEN_KEY)
    clientStorage.persistent.setItem(TOKEN_KEY, token)
  } else {
    clientStorage.persistent.removeItem(TOKEN_KEY)
    clientStorage.session.setItem(TOKEN_KEY, token)
  }
  clientStorage.persistent.setItem(AUTO_LOGIN_KEY, autoLogin ? 'on' : 'off')
}

/**
 * 开关自动登录。切换时**立刻**把当前令牌搬到对应存储：关闭后不用等下次登录，
 * 关掉浏览器就已经是退出状态。
 */
export function setAutoLogin(value: boolean): void {
  writeToken(getToken(), value)
}

export function getCachedUser(): Member | null {
  try {
    const raw = clientStorage.persistent.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as Member) : null
  } catch {
    return null
  }
}

function persist(token: string, user: Member, autoLogin = getAutoLogin()) {
  writeToken(token, autoLogin)
  try {
    clientStorage.persistent.setItem(USER_KEY, JSON.stringify(user))
  } catch {
    // 用户缓存写失败不影响登录态：本次会话仍可用
  }
}

/**
 * 覆盖当前登录用户的本地缓存。
 *
 * 改昵称 / 头像后外壳（侧栏、顶栏）要立刻变，而它读的是本地缓存；
 * 重新拉一次 `/me` 也行，但会多一个往返，且期间界面会闪一下旧值。
 */
export function updateCachedUser(user: Member): void {
  persist(getToken(), user)
}

export function clearSession() {
  clientStorage.persistent.removeItem(TOKEN_KEY)
  clientStorage.persistent.removeItem(USER_KEY)
  clientStorage.session.removeItem(TOKEN_KEY)
  // 退出 / 令牌失效时清空跨页面资源缓存，避免下一个账号读到上一个账号的列表
  invalidateResources()
}

async function toError(response: Response): Promise<Error> {
  let detail = `请求失败（HTTP ${response.status}）`
  try {
    const body = (await response.json()) as { detail?: string; error?: string }
    detail = body.detail || body.error || detail
  } catch {
    // 非 JSON 错误页，保留默认文案
  }
  const error = new Error(detail)
  ;(error as Error & { status?: number }).status = response.status
  return error
}

/** 统一请求：自动附加令牌，401 时清理会话。 */
export async function authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers)
  const token = getToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const response = await fetch(input, { ...init, headers })
  if (response.status === 401 && token) {
    clearSession()
    unauthorizedHandler?.()
  }
  return response
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authFetch(apiUrl(path), {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!response.ok) {
    throw await toError(response)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

// ---------- 登录 ----------

/** 未登录可读的认证能力开关（注册 / 找回密码入口是否可见）。 */
export async function fetchAuthConfig(): Promise<AuthConfig> {
  const response = await fetch(apiUrl('/auth/config'))
  if (!response.ok) {
    throw await toError(response)
  }
  return (await response.json()) as AuthConfig
}

/**
 * 开放注册：成功后后端直接签发令牌，返回与登录相同的结果。
 * 与登录一样按「自动登录」开关决定令牌存持久存储还是会话存储。
 */
export async function register(
  payload: RegisterPayload,
  options: { autoLogin?: boolean } = {},
): Promise<LoginResponse> {
  const response = await fetch(apiUrl('/auth/register'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    throw await toError(response)
  }
  const data = (await response.json()) as LoginResponse
  persist(data.token, data.user, options.autoLogin ?? getAutoLogin())
  return data
}

export async function login(
  account: string,
  password: string,
  options: { autoLogin?: boolean } = {},
): Promise<LoginResponse> {
  const response = await fetch(apiUrl('/auth/login'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ account, password }),
  })
  if (!response.ok) {
    throw await toError(response)
  }
  const data = (await response.json()) as LoginResponse
  persist(data.token, data.user, options.autoLogin ?? getAutoLogin())
  return data
}

// ---------- 已保存的账号 ----------

export function listSavedAccounts(): SavedAccount[] {
  try {
    const raw = clientStorage.persistent.getItem(ACCOUNTS_KEY)
    const parsed: unknown = raw ? JSON.parse(raw) : []
    if (!Array.isArray(parsed)) return []
    return parsed.filter(
      (item): item is SavedAccount =>
        typeof item === 'object' &&
        item !== null &&
        typeof (item as SavedAccount).account === 'string',
    )
  } catch {
    return []
  }
}

function writeSavedAccounts(list: SavedAccount[]): void {
  try {
    clientStorage.persistent.setItem(
      ACCOUNTS_KEY,
      JSON.stringify(list.slice(0, MAX_SAVED_ACCOUNTS)),
    )
  } catch {
    // 忽略：存不下就只是下次要重新输账号
  }
}

function sameAccount(left: string, right: string): boolean {
  return left.trim().toLowerCase() === right.trim().toLowerCase()
}

/**
 * 记下这个账号（最近登录的排最前）。
 *
 * `password` 省略 = 只记账号：上一轮存过的密码也会一起被清掉，
 * 因为调用方取消勾选「记住密码」就是要它消失。
 */
export function rememberAccount(
  account: string,
  options: { password?: string; user?: Member } = {},
): void {
  const name = account.trim()
  if (!name) return
  const stored = listSavedAccounts()
  const previous = stored.find((item) => sameAccount(item.account, name))
  const rest = stored.filter((item) => !sameAccount(item.account, name))
  writeSavedAccounts([
    {
      account: name,
      display_name: options.user?.display_name ?? previous?.display_name,
      // 成员信息带回来了就以它为准（含「已解绑邮箱」→ undefined）；没带则沿用旧值
      email: options.user ? (options.user.email ?? undefined) : previous?.email,
      password: options.password,
      last_login_at: new Date().toISOString(),
    },
    ...rest,
  ])
}

/** 从登录页移除一个已保存的账号（只删本地记录，不动服务器上的账号）。 */
export function forgetAccount(account: string): void {
  writeSavedAccounts(listSavedAccounts().filter((item) => !sameAccount(item.account, account)))
}

/** 密码重置后清掉本机保存的旧密码，但保留账号在列表里的位置。 */
export function forgetAccountPassword(account: string): void {
  writeSavedAccounts(
    listSavedAccounts().map((item) => {
      if (!sameAccount(item.account, account)) return item
      const { password: _password, ...rest } = item
      return rest
    }),
  )
}

/** 注销当前账号（不可恢复）：需要再输一次密码。 */
export async function deleteAccount(
  password: string,
): Promise<{ successor_id: string; deleted: Record<string, number> }> {
  return requestJson<{ successor_id: string; deleted: Record<string, number> }>('/auth/account', {
    method: 'DELETE',
    body: JSON.stringify({ password }),
  })
}

export async function logout(): Promise<void> {
  try {
    await authFetch(apiUrl('/auth/logout'), { method: 'POST' })
  } catch {
    // 退出失败也要清本地态
  }
  clearSession()
}

export async function fetchMe(): Promise<Member> {
  const user = await requestJson<Member>('/auth/me')
  persist(getToken(), user)
  return user
}

export async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
  await requestJson<void>('/auth/password', {
    method: 'POST',
    body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
  })
}

export async function requestPasswordReset(account: string): Promise<EmailCodeResponse> {
  const response = await fetch(apiUrl('/auth/reset/request'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ account }),
  })
  if (!response.ok) {
    throw await toError(response)
  }
  return (await response.json()) as EmailCodeResponse
}

export async function confirmPasswordReset(
  account: string,
  code: string,
  newPassword: string,
): Promise<void> {
  const response = await fetch(apiUrl('/auth/reset/confirm'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ account, code, new_password: newPassword }),
  })
  if (!response.ok) {
    throw await toError(response)
  }
}

// ---------- 邮箱验证码登录与邮箱绑定 ----------

/**
 * 登录页验证码登录：按用户名（或邮箱）读取该账号「预留邮箱」的脱敏线索。
 *
 * 公开接口，只返回前后几位掩码（`a***e@example.com`）或 null（账号不存在 / 停用 /
 * 未绑定邮箱，不区分原因）；换设备 / 新浏览器也能看到，接口不返回完整地址。
 */
export async function fetchEmailLoginHint(account: string): Promise<string | null> {
  const response = await fetch(apiUrl('/auth/email-login/hint'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ account }),
  })
  if (!response.ok) {
    throw await toError(response)
  }
  const data = (await response.json()) as { email_hint?: unknown }
  return typeof data.email_hint === 'string' ? data.email_hint : null
}

/**
 * 发送邮箱登录验证码。只有完整邮箱与该账号的预留邮箱完全一致才发码；
 * 不一致 / 未绑定 / 已停用统一返回 `sent=false` 且 `email_hint` 为空。
 */
export async function requestEmailLogin(
  email: string,
  account?: string,
): Promise<EmailCodeResponse> {
  const response = await fetch(apiUrl('/auth/email-login/request'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(account ? { email, account } : { email }),
  })
  if (!response.ok) {
    throw await toError(response)
  }
  return (await response.json()) as EmailCodeResponse
}

/** 验证码登录：成功后与密码登录走同一套令牌持久化。 */
export async function loginWithEmailCode(
  email: string,
  code: string,
  options: { autoLogin?: boolean } = {},
): Promise<LoginResponse> {
  const response = await fetch(apiUrl('/auth/email-login/confirm'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, code }),
  })
  if (!response.ok) {
    throw await toError(response)
  }
  const data = (await response.json()) as LoginResponse
  persist(data.token, data.user, options.autoLogin ?? getAutoLogin())
  return data
}

/** 绑定 / 更换邮箱：验证当前密码后，验证码发往新邮箱。 */
export async function requestBindEmail(
  email: string,
  currentPassword: string,
): Promise<EmailCodeResponse> {
  return requestJson<EmailCodeResponse>('/auth/email/request', {
    method: 'POST',
    body: JSON.stringify({ email, current_password: currentPassword }),
  })
}

/** 校验验证码并写入新邮箱；成功返回最新成员并刷新本地缓存。 */
export async function confirmBindEmail(email: string, code: string): Promise<Member> {
  const user = await requestJson<Member>('/auth/email/confirm', {
    method: 'POST',
    body: JSON.stringify({ email, code }),
  })
  updateCachedUser(user)
  return user
}

/** 自己改资料：昵称不需要密码；改登录名必须带 current_password。 */
export async function updateProfile(payload: {
  display_name?: string
  username?: string
  current_password?: string
}): Promise<Member> {
  const user = await requestJson<Member>('/profile', {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
  updateCachedUser(user)
  return user
}

/** 上传头像（PNG / JPEG，≤2MB）。服务端按魔数校验，不看扩展名。 */
export async function uploadAvatar(file: File): Promise<Member> {
  const form = new FormData()
  form.append('file', file)
  const response = await authFetch(apiUrl('/profile/avatar'), { method: 'POST', body: form })
  if (!response.ok) {
    throw await toError(response)
  }
  const user = (await response.json()) as Member
  updateCachedUser(user)
  return user
}

/** 成员头像地址（接口需要登录态，调用方用 authFetch 读取 blob）。 */
export function memberAvatarUrl(userId: string): string {
  return apiUrl(`/profile/avatar/${encodeURIComponent(userId)}`)
}

export async function removeAvatar(): Promise<Member> {
  const user = await requestJson<Member>('/profile/avatar', { method: 'DELETE' })
  updateCachedUser(user)
  return user
}

// ---------- 成员管理 ----------

export async function listMembers(): Promise<Member[]> {
  const data = await requestJson<{ items: Member[] }>('/members')
  return data.items
}

export async function createMember(payload: {
  username: string
  display_name: string
  email?: string
  password: string
  role: string
}): Promise<Member> {
  return requestJson<Member>('/members', { method: 'POST', body: JSON.stringify(payload) })
}

export async function updateMember(
  userId: string,
  payload: { display_name?: string; email?: string; role?: string; status?: string },
): Promise<Member> {
  const member = await requestJson<Member>(`/members/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
  // 角色 / 状态变化会影响知识库访问能力，清掉列表缓存
  invalidateResources()
  return member
}

export async function resetMemberPassword(userId: string, newPassword: string): Promise<void> {
  await requestJson<void>(`/members/${encodeURIComponent(userId)}/password`, {
    method: 'POST',
    body: JSON.stringify({ new_password: newPassword }),
  })
}

// ---------- API 密钥（对外接口） ----------

export interface ApiKey {
  key_id: string
  user_id: string
  label: string
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

export async function listApiKeys(userId?: string): Promise<ApiKey[]> {
  const suffix = userId ? `?user_id=${encodeURIComponent(userId)}` : ''
  const data = await requestJson<{ items: ApiKey[] }>(`/api-keys${suffix}`)
  return data.items
}

export async function createApiKey(
  label: string,
  userId?: string,
): Promise<ApiKey & { key: string }> {
  return requestJson<ApiKey & { key: string }>('/api-keys', {
    method: 'POST',
    body: JSON.stringify({ label, user_id: userId }),
  })
}

export async function revokeApiKey(keyId: string): Promise<void> {
  await requestJson<void>(`/api-keys/${encodeURIComponent(keyId)}`, { method: 'DELETE' })
}

export interface McpToken {
  token_id: string
  user_id: string
  label: string
  scopes: string[]
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

export async function listMcpTokens(userId?: string): Promise<McpToken[]> {
  const suffix = userId ? `?user_id=${encodeURIComponent(userId)}` : ''
  const data = await requestJson<{ items: McpToken[] }>(`/mcp-tokens${suffix}`)
  return data.items
}

export async function createMcpToken(
  label: string,
  scopes: string[],
  userId?: string,
): Promise<McpToken & { token: string }> {
  return requestJson<McpToken & { token: string }>('/mcp-tokens', {
    method: 'POST',
    body: JSON.stringify({ label, scopes, user_id: userId }),
  })
}

export async function revokeMcpToken(tokenId: string): Promise<void> {
  await requestJson<void>(`/mcp-tokens/${encodeURIComponent(tokenId)}`, { method: 'DELETE' })
}
