// @vitest-environment happy-dom
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vite-plus/test'

import { useElapsedSeconds } from './useElapsedSeconds'

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-01-01T00:00:00Z'))
})

afterEach(() => {
  vi.useRealTimers()
})

describe('useElapsedSeconds', () => {
  it('运行中按秒递增', () => {
    const startedAt = Date.now() - 5_000
    const { result } = renderHook(() => useElapsedSeconds(startedAt, true))

    expect(result.current).toBe(5)

    act(() => {
      vi.advanceTimersByTime(3_000)
    })
    expect(result.current).toBe(8)
  })

  it('未运行时不启动计时', () => {
    const startedAt = Date.now() - 5_000
    const { result } = renderHook(() => useElapsedSeconds(startedAt, false))

    act(() => {
      vi.advanceTimersByTime(3_000)
    })
    expect(result.current).toBe(5)
  })

  it('没有开始时间返回 0', () => {
    const { result } = renderHook(() => useElapsedSeconds(null, true))
    expect(result.current).toBe(0)
  })
})
