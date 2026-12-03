import type { ResolvedTheme } from './config'

/**
 * 材质角色层（`--ws-*`）。
 *
 * 颜色的单一来源仍是 `theme/config.ts` 的色板；这里只把「同一批颜色」翻译成
 * CSS 可以直接消费的角色：表面 / 线 / 受光 / 强调 / 坞 / 阴影。
 * 组件只读角色，不读色板裸值，也不在页面里写死 hex。
 *
 * 值与 self-web 的 Mica Alt 对齐：
 * - 深色：底色 #0c1714 + 面板 #1c2a30，靠色相与明度双差分层；
 * - 浅色：底色 #d0e2db + 面板 #f2f8f9，同一关系的「高曝光档」。
 */
export type CssVarName = `--ws-${string}`
export type CssVars = Record<CssVarName, string>

const DARK: CssVars = {
  // 底色与页级柔光
  '--ws-bg': '#0c1714',
  '--ws-glow-1': 'rgba(95, 209, 181, 0.16)',
  '--ws-glow-2': 'rgba(76, 150, 190, 0.12)',

  // 表面：chrome（导航 / 侧栏）比 card（正文）更实
  '--ws-surface-chrome': 'rgba(28, 42, 48, 0.90)',
  '--ws-surface-card': 'rgba(28, 42, 48, 0.80)',
  '--ws-surface-card-hover': 'rgba(28, 42, 48, 0.62)',
  '--ws-surface-raised': 'rgba(95, 209, 181, 0.16)',
  '--ws-surface-popover': '#1c2a30',

  // 线与受光：rim 是面结束处的一线光，不是描边
  '--ws-line': 'rgba(120, 190, 180, 0.22)',
  '--ws-line-soft': 'rgba(120, 190, 180, 0.12)',
  '--ws-sheen': 'rgba(210, 255, 245, 0.09)',
  '--ws-edge': 'rgba(150, 220, 205, 0.16)',
  '--ws-rim': 'rgba(190, 245, 230, 0.14)',

  // 文字
  '--ws-ink': '#e8eded',
  '--ws-ink-dim': '#b0c4c4',
  '--ws-ink-muted': '#93a9aa',

  // 强调色：只有一套青绿
  '--ws-accent-solid': '#11665f',
  '--ws-accent-top': '#177a70',
  '--ws-accent-ink': '#f1f8f5',
  '--ws-accent-sheen': 'rgba(210, 245, 235, 0.12)',
  '--ws-accent-fill': 'linear-gradient(180deg, #177a70, #11665f)',
  '--ws-accent-soft': 'rgba(95, 209, 181, 0.20)',
  '--ws-accent-border': 'rgba(95, 209, 181, 0.58)',

  // 可点胶囊 / 浅键
  '--ws-chip': 'rgba(95, 209, 181, 0.10)',
  '--ws-chip-hover': 'rgba(95, 209, 181, 0.18)',
  '--ws-chip-sheen': 'rgba(210, 255, 245, 0.085)',

  // 底部浮坞
  '--ws-dock-bg': 'rgba(28, 42, 48, 0.80)',
  '--ws-dock-key': 'rgba(95, 209, 181, 0.14)',
  '--ws-dock-sheen': 'rgba(210, 255, 245, 0.10)',

  // 遮罩与阴影
  '--ws-scrim': 'rgba(0, 0, 0, 0.55)',
  '--ws-shadow-raised': '0 6px 16px rgba(0, 0, 0, 0.45)',
  '--ws-shadow-popover': '0 18px 48px -18px rgba(0, 0, 0, 0.50)',
}

const LIGHT: CssVars = {
  '--ws-bg': '#d0e2db',
  '--ws-glow-1': 'rgba(120, 180, 170, 0.14)',
  '--ws-glow-2': 'rgba(110, 140, 150, 0.10)',

  '--ws-surface-chrome': 'rgba(231, 240, 242, 0.66)',
  '--ws-surface-card': 'rgba(242, 248, 249, 0.78)',
  '--ws-surface-card-hover': 'rgba(242, 248, 249, 0.58)',
  '--ws-surface-raised': 'rgba(15, 118, 110, 0.10)',
  '--ws-surface-popover': '#f3f9fa',

  '--ws-line': 'rgba(90, 140, 130, 0.26)',
  '--ws-line-soft': 'rgba(90, 140, 130, 0.14)',
  '--ws-sheen': 'rgba(246, 255, 252, 0.85)',
  '--ws-edge': 'rgba(15, 118, 110, 0.13)',
  '--ws-rim': 'rgba(15, 118, 110, 0.22)',

  '--ws-ink': '#162221',
  '--ws-ink-dim': '#3f5656',
  '--ws-ink-muted': '#465a5a',

  '--ws-accent-solid': '#0f766e',
  '--ws-accent-top': '#128175',
  '--ws-accent-ink': '#f4faf8',
  '--ws-accent-sheen': 'rgba(204, 250, 238, 0.24)',
  '--ws-accent-fill': 'linear-gradient(180deg, #128175, #0f766e)',
  '--ws-accent-soft': 'rgba(15, 118, 110, 0.12)',
  '--ws-accent-border': 'rgba(15, 118, 110, 0.55)',

  '--ws-chip': 'rgba(15, 118, 110, 0.08)',
  '--ws-chip-hover': 'rgba(15, 118, 110, 0.13)',
  '--ws-chip-sheen': 'rgba(224, 255, 248, 0.52)',

  '--ws-dock-bg': 'rgba(242, 248, 249, 0.78)',
  '--ws-dock-key': 'rgba(15, 118, 110, 0.10)',
  '--ws-dock-sheen': 'rgba(228, 255, 249, 0.52)',

  '--ws-scrim': 'rgba(20, 40, 36, 0.32)',
  '--ws-shadow-raised': '0 4px 12px rgba(30, 60, 55, 0.10)',
  '--ws-shadow-popover': '0 18px 48px -18px rgba(30, 60, 55, 0.22)',
}

/** 深浅两套材质 token（只读，避免调用方意外改动单一来源）。 */
export const THEME_CSS_VARS: Record<ResolvedTheme, Readonly<CssVars>> = {
  dark: DARK,
  light: LIGHT,
} as const

/** 与主题无关的固定 token：字体栈与等宽回退。 */
export const STATIC_CSS_VARS: Readonly<CssVars> = {
  '--ws-font-mono':
    "'JetBrains Mono', 'SF Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
}

/** 生成某一主题的完整 `--ws-*` 变量表。 */
export function buildCssVars(mode: ResolvedTheme): CssVars {
  return { ...STATIC_CSS_VARS, ...THEME_CSS_VARS[mode] }
}

/**
 * 把 token 写到 `document.documentElement`。
 *
 * 在 `main.tsx` 里于首次渲染前调用一次（避免首屏拿到空变量），
 * 之后由 `useUiPreferences` 在主题切换时重写。
 */
export function applyThemeCssVars(mode: ResolvedTheme): void {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  for (const [name, value] of Object.entries(buildCssVars(mode))) {
    root.style.setProperty(name, value)
  }
}
