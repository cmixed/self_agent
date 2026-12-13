import { describe, expect, it } from 'vite-plus/test'

import type { TaskSummary } from '../types/api'
import { deletableTaskIds, pruneSelection, toggleAllSelection } from './taskSelection'

function task(id: string, status = 'completed'): TaskSummary {
  return {
    task_id: id,
    query: `任务 ${id}`,
    status,
    output_mode: 'generate',
    created_at: '2026-12-13T10:00:00+08:00',
    finished_at: '2026-12-13T10:01:00+08:00',
    retry_count: 0,
    failed_chapters: [],
  }
}

describe('deletableTaskIds', () => {
  it('排除运行中的任务', () => {
    const tasks = [task('a'), task('b', 'running'), task('c', 'failed')]
    expect(deletableTaskIds(tasks)).toEqual(['a', 'c'])
  })
})

describe('pruneSelection', () => {
  it('剔掉已删除与转为运行中的任务，保留原有顺序', () => {
    const tasks = [task('b'), task('c', 'running')]
    expect(pruneSelection(['c', 'gone', 'b'], tasks)).toEqual(['b'])
  })

  it('无变化时返回同一引用，避免多余渲染', () => {
    const selected = ['a', 'b']
    const tasks = [task('a'), task('b')]
    expect(pruneSelection(selected, tasks)).toBe(selected)
  })

  it('全部失效时清空', () => {
    expect(pruneSelection(['x'], [task('a')])).toEqual([])
  })
})

describe('toggleAllSelection', () => {
  it('未全选时选中全部可删任务', () => {
    const tasks = [task('a'), task('b', 'running'), task('c')]
    expect(toggleAllSelection([], tasks)).toEqual(['a', 'c'])
  })

  it('已全选时清空', () => {
    const tasks = [task('a'), task('c')]
    expect(toggleAllSelection(['a', 'c'], tasks)).toEqual([])
  })

  it('没有可删任务时不产生「全选中空集」的死循环状态', () => {
    const tasks = [task('a', 'running')]
    expect(toggleAllSelection([], tasks)).toEqual([])
  })
})
