import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { SOLO_MODE_STORAGE_KEY } from '../theme/config'

function readSoloMode(): boolean {
  try {
    return localStorage.getItem(SOLO_MODE_STORAGE_KEY) === '1'
  } catch {
    // 隐私模式等场景下 localStorage 不可用
    return false
  }
}

function writeSoloMode(enabled: boolean): void {
  try {
    localStorage.setItem(SOLO_MODE_STORAGE_KEY, enabled ? '1' : '0')
  } catch {
    // 忽略写入失败，不影响本次会话内的切换
  }
}

interface SoloModeValue {
  /** 是否处于单人模式：为 true 时界面隐藏团队相关入口 */
  soloMode: boolean
  setSoloMode: (enabled: boolean) => void
}

const SoloModeContext = createContext<SoloModeValue | null>(null)

/**
 * 单人模式（浏览器级偏好，存 localStorage）。
 *
 * 只控制界面入口的显隐，不动后端数据与接口：关闭后所有团队入口原样恢复。
 * 与主题 / 板块胶囊开关一样按浏览器保存，不写入用户偏好表。
 */
export function SoloModeProvider({ children }: { children: ReactNode }) {
  const [soloMode, setSoloModeState] = useState(readSoloMode)
  const setSoloMode = useCallback((enabled: boolean) => {
    writeSoloMode(enabled)
    setSoloModeState(enabled)
  }, [])
  const value = useMemo<SoloModeValue>(() => ({ soloMode, setSoloMode }), [soloMode, setSoloMode])
  return <SoloModeContext.Provider value={value}>{children}</SoloModeContext.Provider>
}

export function useSoloMode(): SoloModeValue {
  const context = useContext(SoloModeContext)
  if (context === null) {
    throw new Error('useSoloMode 必须在 SoloModeProvider 内部使用')
  }
  return context
}
