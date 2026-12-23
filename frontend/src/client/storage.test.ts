import { describe, expect, it } from 'vite-plus/test'

import { createBrowserStorage, createMemoryStorage } from './storage'

describe('client storage', () => {
  it('内存存储可读写成删', () => {
    const storage = createMemoryStorage()
    expect(storage.getItem('token')).toBeNull()
    storage.setItem('token', 'abc')
    expect(storage.getItem('token')).toBe('abc')
    storage.removeItem('token')
    expect(storage.getItem('token')).toBeNull()
  })

  it('浏览器存储不可用时退回内存，调用方无需 try/catch', () => {
    const storage = createBrowserStorage(() => {
      throw new Error('blocked')
    })
    storage.setItem('token', 'abc')
    expect(storage.getItem('token')).toBe('abc')
    storage.removeItem('token')
    expect(storage.getItem('token')).toBeNull()
  })

  it('写入因配额失败时只落到内存，已有值仍能从真实存储读到', () => {
    const data = new Map<string, string>([
      ['old', '1'],
      ['stale', 'old-value'],
    ])
    const fake = {
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, value: string) => {
        if (key === 'full' || key === 'stale') throw new Error('quota')
        data.set(key, value)
      },
      removeItem: (key: string) => {
        data.delete(key)
      },
    } as unknown as Storage
    const storage = createBrowserStorage(() => fake)
    expect(storage.getItem('old')).toBe('1')
    storage.setItem('full', 'x')
    expect(data.has('full')).toBe(false)
    expect(storage.getItem('full')).toBe('x')
    // 已有键写入失败时，真实存储里的旧值不能盖过内存中的新值
    storage.setItem('stale', 'new-value')
    expect(data.get('stale')).toBe('old-value')
    expect(storage.getItem('stale')).toBe('new-value')
    storage.removeItem('stale')
    expect(storage.getItem('stale')).toBeNull()
    storage.setItem('new', 'y')
    expect(data.get('new')).toBe('y')
    expect(storage.getItem('new')).toBe('y')
  })
})
