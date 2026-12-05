import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  FeedbackRoundsView,
  LabelIntakeItem,
  OverviewResult,
  PageResult,
  ReceiptCheck,
  SampleReceiptCheck,
} from '@/data/types'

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
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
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

/* ---------- 纠错反馈：人工标签批量办理 ---------- */

async function postFeedback(path: string, body: unknown): Promise<ActionResult> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return await response.json()
}

export function intakeFeedbackLabels(items: LabelIntakeItem[]): Promise<ActionResult> {
  return postFeedback('/api/feedback/labels/batch', { items })
}

export function setFeedbackReviewers(id: number, reviewers: string): Promise<ActionResult> {
  return postFeedback(`/api/feedback/${id}/reviewers`, { 复核人: reviewers })
}

export function registerFeedbackVersion(id: number, version: string, note: string): Promise<ActionResult> {
  return postFeedback(`/api/feedback/${id}/versions`, { 版本: version, 说明: note })
}

export function proposeFeedbackAdoption(
  id: number,
  payload: { 版本: string; 标签: string; 样本编号: string; 训练员: string },
): Promise<ActionResult> {
  return postFeedback(`/api/feedback/${id}/adoptions`, payload)
}

export function adjudicateFeedback(
  id: number,
  payload: { 版本: string; 裁定标签: string; 裁定人: string; 说明: string },
): Promise<ActionResult> {
  return postFeedback(`/api/feedback/${id}/adjudications`, payload)
}

export async function loadFeedbackRounds(id: number): Promise<FeedbackRoundsView> {
  const response = await request(`/api/feedback/${id}/rounds`)
  if (!response.ok) throw new Error('标签办理进度读取失败')
  return await response.json()
}

export async function checkFeedbackReceipt(receiptNo: string): Promise<ReceiptCheck> {
  const response = await request(`/api/feedback/receipts/${encodeURIComponent(receiptNo)}`)
  if (!response.ok) throw new Error(`小票${receiptNo}不存在`)
  return await response.json()
}

export async function checkSampleReceipt(sampleNo: string): Promise<SampleReceiptCheck> {
  const response = await request(`/api/feedback/sample-receipts/${encodeURIComponent(sampleNo)}`)
  if (!response.ok) throw new Error(`样本${sampleNo}未关联小票或不存在`)
  return await response.json()
}
