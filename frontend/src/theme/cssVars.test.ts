import { readFileSync } from 'node:fs'

import { describe, expect, it } from 'vite-plus/test'

import { THEME_CSS_VARS, buildCssVars } from './cssVars'

const REQUIRED: Array<keyof (typeof THEME_CSS_VARS)['dark']> = [
  '--ws-bg',
  '--ws-surface-chrome',
  '--ws-surface-card',
  '--ws-surface-popover',
  '--ws-line',
  '--ws-sheen',
  '--ws-edge',
  '--ws-rim',
  '--ws-accent-solid',
  '--ws-accent-top',
  '--ws-accent-ink',
  '--ws-accent-fill',
  '--ws-chip',
  '--ws-chip-hover',
  '--ws-chip-sheen',
  '--ws-dock-bg',
  '--ws-dock-key',
  '--ws-scrim',
  '--ws-glow-1',
  '--ws-glow-2',
  '--ws-font-mono',
]

/** 把 CSS 里某个同名变量块解析成键值表；没有该变量返回 null。 */
function parseBlock(css: string, selector: RegExp, requiredKey: string) {
  for (const match of css.matchAll(selector)) {
    const body = match[1] ?? ''
    const vars: Record<string, string> = {}
    for (const line of body.split(';')) {
      const index = line.indexOf(':')
      if (index === -1) continue
      const name = line.slice(0, index).trim()
      if (!name.startsWith('--')) continue
      vars[name] = line.slice(index + 1).trim()
    }
    if (requiredKey in vars) return vars
  }
  return null
}

/** 比较前统一空白与小数尾零，避免 0.90 / 0.9 这种排版差异造成误报。 */
function normalize(value: string): string {
  return value
    .replace(/\s+/g, '')
    .toLowerCase()
    .replace(/(\d+\.\d*?)0+(?=[,)]|$)/g, '$1')
}

describe('buildCssVars', () => {
  it('深浅两套都包含完整角色，且关键值非空', () => {
    for (const mode of ['dark', 'light'] as const) {
      const vars = buildCssVars(mode)
      for (const name of REQUIRED) {
        expect(vars[name], `${mode} 缺少 ${name}`).toBeTruthy()
      }
    }
  })

  it('强调色两套不同，实心态是渐变', () => {
    const dark = buildCssVars('dark')
    const light = buildCssVars('light')

    expect(dark['--ws-accent-solid']).not.toBe(light['--ws-accent-solid'])
    expect(dark['--ws-accent-fill']).toContain('linear-gradient')
    expect(light['--ws-accent-fill']).toContain('linear-gradient')
    expect(dark['--ws-accent-ink']).toMatch(/^#/)
    expect(light['--ws-accent-ink']).toMatch(/^#/)
  })

  it('底色沿用 self-web 的 Mica Alt 双主题', () => {
    expect(buildCssVars('dark')['--ws-bg']).toBe('#0c1714')
    expect(buildCssVars('light')['--ws-bg']).toBe('#d0e2db')
  })
})

describe('index.css 首帧兜底与单一来源一致', () => {
  const css = readFileSync(new URL('../index.css', import.meta.url), 'utf8')

  it('深色 :root 兜底与 THEME_CSS_VARS.dark 同值', () => {
    const block = parseBlock(css, /:root\s*\{([^}]*)\}/g, '--ws-bg')
    expect(block).not.toBeNull()
    for (const name of REQUIRED) {
      if (name === '--ws-font-mono') continue // 多行字体栈，排版不同但语义一致
      expect(normalize(block![name]), `:root 的 ${name} 与 cssVars.ts 不一致`).toBe(
        normalize(THEME_CSS_VARS.dark[name]),
      )
    }
  })

  it('浅色 html[data-theme=light] 兜底与 THEME_CSS_VARS.light 同值', () => {
    const block = parseBlock(css, /html\[data-theme='light'\]\s*\{([^}]*)\}/g, '--ws-bg')
    expect(block).not.toBeNull()
    for (const name of REQUIRED) {
      if (name === '--ws-font-mono') continue
      expect(normalize(block![name]), `浅色兜底的 ${name} 与 cssVars.ts 不一致`).toBe(
        normalize(THEME_CSS_VARS.light[name]),
      )
    }
  })
})
