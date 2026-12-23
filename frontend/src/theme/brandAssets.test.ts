import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vite-plus/test'

describe('brand assets', () => {
  it('Web favicon 与 branding/app-icon.svg 保持同步', () => {
    const canonical = readFileSync(resolve(process.cwd(), '../branding/app-icon.svg'), 'utf8')
    const favicon = readFileSync(resolve(process.cwd(), 'public/favicon.svg'), 'utf8')
    expect(favicon).toBe(canonical)
  })
})
