import { afterEach, describe, expect, it, vi } from 'vite-plus/test'

import { cachedResource, invalidateResources } from './resourceCache'

afterEach(() => {
  invalidateResources()
  vi.restoreAllMocks()
})

describe('cachedResource', () => {
  it('同一 key 的并发请求只发一次，TTL 内直接复用', async () => {
    let calls = 0
    const load = async () => {
      calls += 1
      return 'value'
    }

    const [first, second] = await Promise.all([
      cachedResource('documents:*', load, 1000),
      cachedResource('documents:*', load, 1000),
    ])
    await cachedResource('documents:*', load, 1000)

    expect(first).toBe('value')
    expect(second).toBe('value')
    expect(calls).toBe(1)
  })

  it('TTL 过期后重新请求', async () => {
    let now = 0
    vi.spyOn(Date, 'now').mockImplementation(() => now)
    let calls = 0
    const load = async () => {
      calls += 1
      return calls
    }

    await cachedResource('categories', load, 1000)
    now = 500
    await cachedResource('categories', load, 1000)
    expect(calls).toBe(1)

    now = 1500
    await cachedResource('categories', load, 1000)
    expect(calls).toBe(2)
  })

  it('写操作清空缓存后重新请求', async () => {
    let calls = 0
    const load = async () => {
      calls += 1
      return calls
    }

    await cachedResource('knowledge-bases', load, 30_000)
    invalidateResources()
    await cachedResource('knowledge-bases', load, 30_000)

    expect(calls).toBe(2)
  })

  it('请求失败不缓存', async () => {
    let calls = 0
    const load = async () => {
      calls += 1
      if (calls === 1) throw new Error('boom')
      return 'ok'
    }

    await expect(cachedResource('documents:*', load, 1000)).rejects.toThrow('boom')
    await expect(cachedResource('documents:*', load, 1000)).resolves.toBe('ok')
    expect(calls).toBe(2)
  })
})
