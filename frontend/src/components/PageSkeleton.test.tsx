// @vitest-environment happy-dom
import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vite-plus/test'

import { LAYOUT, PAGE_MAX_WIDTHS } from '../theme/config'
import { PAGES } from '../state/nav'
import PageSkeleton from './PageSkeleton'

afterEach(cleanup)

/** 骨架最外层容器：必须与 PageContainer 同构（限宽 + 居中），否则大屏下会横向跳动。 */
function rootOf(container: HTMLElement): HTMLElement {
  const root = container.firstElementChild
  if (!(root instanceof HTMLElement)) throw new Error('骨架没有渲染根节点')
  return root
}

describe('PageSkeleton 横向对齐', () => {
  it.each(PAGES)('%s 的骨架限宽与真实页面一致', (page) => {
    const { container } = render(<PageSkeleton page={page} />)
    const root = rootOf(container)
    expect(root.className).toContain('page-container')
    expect(root.style.maxWidth).toBe(`${PAGE_MAX_WIDTHS[page]}px`)
  })

  it('无 page 的兜底骨架走默认限宽', () => {
    const { container } = render(<PageSkeleton />)
    const root = rootOf(container)
    expect(root.className).toContain('page-container')
    expect(root.style.maxWidth).toBe(`${LAYOUT.pageMaxWidth}px`)
  })
})
