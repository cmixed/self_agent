/** 历史任务的批量删除选中逻辑（纯函数，便于单测）。 */

import type { TaskSummary } from '../types/api'

/** 可删除的任务：运行中的不能删（执行线程仍在写库），因此不参与勾选与全选。 */
export function deletableTaskIds(tasks: readonly TaskSummary[]): string[] {
  return tasks.filter((task) => task.status !== 'running').map((task) => task.task_id)
}

/**
 * 把选区裁剪到「当前仍可删」的任务上。
 *
 * 刷新后会出现两类失效选中：任务在别处被删了、或任务刚开始运行。留着的后果是
 * 「已选 N 项」把用户点不到的行也算进去，删除时数量和预期不符。
 *
 * 无变化时返回**原数组引用**：调用方多在 effect 里 setState，返回新数组会白白
 * 触发一轮渲染。
 */
export function pruneSelection(selected: string[], tasks: readonly TaskSummary[]): string[] {
  const alive = new Set(deletableTaskIds(tasks))
  const next = selected.filter((taskId) => alive.has(taskId))
  return next.length === selected.length ? selected : next
}

/** 全选 / 取消全选：已全选则清空，否则选中全部可删任务。 */
export function toggleAllSelection(
  selected: readonly string[],
  tasks: readonly TaskSummary[],
): string[] {
  const all = deletableTaskIds(tasks)
  return selected.length === all.length && all.length > 0 ? [] : all
}
