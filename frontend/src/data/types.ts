/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: Record<string, unknown> | null
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 纠错反馈-人工标签批量办理 */
export type LabelIntakeItem = {
  纠错编号: string
  版本: string
  复核人: string
  签字: string
  标签?: string
  弃权?: boolean
}

export type LabelIntakeResult = {
  ok: boolean
  message: string
  纠错编号?: string
  版本?: string
  复核人?: string
  重复?: boolean
  迟到?: boolean
}

export type VoteSource = { 复核人: string; 签字: string }

export type Adjudication = {
  版本: string
  裁定标签: string
  裁定人: string
  说明: string
  序号: number
}

export type Receipt = {
  小票号: string
  文本身份: string
  版本: string
  采用标签: string
  票源: VoteSource[]
  样本编号: string
  训练员: string
  依据裁定: number | null
  序号: number
}

export type FeedbackRound = {
  版本: string
  说明: string
  票数: Record<string, number>
  票源: Record<string, VoteSource[]>
  弃权: string[]
  待收: string[]
  未裁定分歧: boolean
  分歧意见: { 复核人: string; 标签: string; 迟到: boolean }[]
  裁定: Adjudication[]
  小票: Receipt[]
}

export type FeedbackRoundsView = {
  id: number
  纠错编号: string
  文本身份: string
  复核人: string[]
  版本: FeedbackRound[]
}

export type ReceiptCheck = {
  小票: Receipt
  纠错编号: string
  文本身份: string
}

export type SampleReceiptCheck = ReceiptCheck & {
  样本: EntryRow
  message: string
}
