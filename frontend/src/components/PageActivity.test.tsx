// @vitest-environment happy-dom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vite-plus/test'

import { PageActivity, usePageActivated, usePageActive } from './PageActivity'
import { PageSearchProvider, usePageSearch, usePageSearchRegistration } from './PageSearch'

afterEach(cleanup)

function SearchPage({ label }: { label: string }) {
  usePageSearchRegistration(label)
  return null
}

/** 两个常驻页面，只有一个处于活跃态（模拟切页后的隐藏页面）。 */
function SearchHarness({ activePage }: { activePage: 'task' | 'kb' }) {
  const { hasSearch, placeholder } = usePageSearch()
  return (
    <>
      <span data-testid="has-search">{hasSearch ? placeholder : 'none'}</span>
      <PageActivity active={activePage === 'task'}>
        <SearchPage label="搜索任务内容" />
      </PageActivity>
      <PageActivity active={activePage === 'kb'}>
        <SearchPage label="搜索知识库" />
      </PageActivity>
    </>
  )
}

function Activated({ onActivate }: { onActivate: () => void }) {
  usePageActivated(onActivate)
  return null
}

function ActiveProbe() {
  return <span data-testid="active">{usePageActive() ? 'yes' : 'no'}</span>
}

describe('PageActivity', () => {
  it('常驻页面只有活跃的那个把搜索注册到总线', () => {
    const { rerender } = render(
      <PageSearchProvider>
        <SearchHarness activePage="task" />
      </PageSearchProvider>,
    )
    expect(screen.getByTestId('has-search').textContent).toBe('搜索任务内容')

    rerender(
      <PageSearchProvider>
        <SearchHarness activePage="kb" />
      </PageSearchProvider>,
    )
    // 旧页 cleanup 先执行、新页 effect 后执行：总线稳定落到新页面
    expect(screen.getByTestId('has-search').textContent).toBe('搜索知识库')
  })

  it('usePageActivated 跳过首次挂载，只在再次回到前台时触发', () => {
    const onActivate = vi.fn()

    function Harness({ active }: { active: boolean }) {
      return (
        <PageActivity active={active}>
          <Activated onActivate={onActivate} />
        </PageActivity>
      )
    }

    const { rerender } = render(<Harness active />)
    expect(onActivate).not.toHaveBeenCalled()

    // 首次挂载由页面自己的初始化负责，不应该立刻再刷一次
    rerender(<Harness active={false} />)
    expect(onActivate).not.toHaveBeenCalled()

    rerender(<Harness active />)
    expect(onActivate).toHaveBeenCalledTimes(1)
  })

  it('未包 PageActivity 时视为活跃，保持旧的挂载即生效行为', () => {
    render(<ActiveProbe />)
    expect(screen.getByTestId('active').textContent).toBe('yes')
  })
})
