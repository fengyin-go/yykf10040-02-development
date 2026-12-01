import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  values: Record<string, string | number> = {},
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

// ===== 当班处置看板专用接口 =====

export type BoardData = {
  班次: string
  通道部位: string
  待接事项: Record<string, unknown>[]
  在办临时措施: Record<string, unknown>[]
  在办恢复防护: Record<string, unknown>[]
  在办整改记录: Record<string, unknown>[]
  部位封护状态: Record<string, Record<string, string>>
  当班隐患: Record<string, unknown>[]
  统计: Record<string, number>
}

export async function loadBoard(shift: string, site = ''): Promise<BoardData> {
  const query = new URLSearchParams({ shift })
  if (site) query.set('site', site)
  const response = await request(`/api/shift-board?${query}`)
  if (!response.ok) throw new Error('当班处置看板读取失败')
  return await response.json()
}

export async function loadHandoverView<T = Record<string, unknown>>(handoverId: number): Promise<T> {
  const response = await request(`/api/shift-board/handovers/${handoverId}`)
  if (!response.ok) throw new Error('接班视图读取失败')
  return await response.json()
}

export async function boardPost(
  path: 'measures' | 'restores' | 'patrol',
  values: Record<string, string | number>,
): Promise<ActionResult> {
  const response = await request(`/api/shift-board/${path}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
