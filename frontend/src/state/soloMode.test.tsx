// @vitest-environment happy-dom
import { act, cleanup, render, renderHook, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vite-plus/test'

import { SOLO_MODE_STORAGE_KEY } from '../theme/config'
import { SoloModeProvider, useSoloMode } from './soloMode'

beforeEach(() => {
  localStorage.clear()
})

afterEach(cleanup)

function Probe() {
  const { soloMode, setSoloMode } = useSoloMode()
  return (
    <button type="button" onClick={() => setSoloMode(!soloMode)}>
      {soloMode ? '单人' : '团队'}
    </button>
  )
}

describe('SoloModeProvider', () => {
  it('默认关闭，切换后写入 localStorage', () => {
    render(
      <SoloModeProvider>
        <Probe />
      </SoloModeProvider>,
    )
    expect(screen.getByRole('button').textContent).toBe('团队')
    act(() => {
      screen.getByRole('button').click()
    })
    expect(screen.getByRole('button').textContent).toBe('单人')
    expect(localStorage.getItem(SOLO_MODE_STORAGE_KEY)).toBe('1')
  })

  it('启动时读取已保存的开关状态', () => {
    localStorage.setItem(SOLO_MODE_STORAGE_KEY, '1')
    const { result } = renderHook(() => useSoloMode(), { wrapper: SoloModeProvider })
    expect(result.current.soloMode).toBe(true)
    act(() => {
      result.current.setSoloMode(false)
    })
    expect(result.current.soloMode).toBe(false)
    expect(localStorage.getItem(SOLO_MODE_STORAGE_KEY)).toBe('0')
  })

  it('在 Provider 外使用时给出明确错误', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => renderHook(() => useSoloMode())).toThrow(
      'useSoloMode 必须在 SoloModeProvider 内部使用',
    )
    spy.mockRestore()
  })
})
