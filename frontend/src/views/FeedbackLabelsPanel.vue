<template>
  <section class="fb-panel" data-testid="feedback-labels-panel">
    <header class="fb-head">
      <h3>人工标签批量办理</h3>
      <p class="fb-tip">
        一次提交多条意见，按原文版本计票：同一签字只记一次，异版不计入本轮；
        至少两份一致且无未裁定实质反对方可采用，采用即开具小票并落入训练样本。
      </p>
    </header>

    <details class="fb-card fb-create">
      <summary>登记新纠错（含复核人名单）</summary>
      <form class="fb-form" @submit.prevent="submitCreate">
        <input v-model="createForm.纠错编号" placeholder="纠错编号（必填）" required />
        <input v-model="createForm.原预测项" placeholder="原预测项（必填）" required />
        <input v-model="createForm.正确结果" placeholder="正确结果（必填）" required />
        <input v-model="createForm.复核人" placeholder="复核人名单，如：梁、田、王" />
        <input v-model="createForm.文本身份" placeholder="文本身份（默认取纠错编号）" />
        <input v-model="createForm.原文版本" placeholder="首个原文版本（默认 V1）" />
        <button class="btn primary" type="submit" :disabled="busy">登记纠错</button>
      </form>
    </details>

    <div class="fb-toolbar">
      <label class="fb-field">
        <span>选择纠错</span>
        <select v-model.number="selectedId" data-testid="fb-select">
          <option v-for="item in entries" :key="item.id" :value="Number(item.id)">
            {{ item.纠错编号 }}｜{{ item.原预测项 }}
          </option>
        </select>
      </label>
      <template v-if="view">
        <span class="fb-meta">文本身份：{{ view.文本身份 }}</span>
        <span class="fb-meta">复核人：{{ view.复核人.join('、') || '未登记' }}</span>
      </template>
      <form v-if="view && !view.复核人.length" class="fb-form" @submit.prevent="submitReviewers">
        <input v-model="reviewersInput" placeholder="登记复核人，如：梁、田、王" />
        <button class="btn" type="submit" :disabled="busy">登记复核人</button>
      </form>
    </div>

    <div v-if="view" class="fb-grid">
      <form class="fb-card" @submit.prevent="submitIntake">
        <h4>批量接收人工标签</h4>
        <div v-for="(row, index) in intakeRows" :key="index" class="fb-intake-row">
          <select v-model="row.版本" title="原文版本">
            <option v-for="v in versionNames" :key="v" :value="v">{{ v }}</option>
          </select>
          <input v-model="row.复核人" placeholder="复核人" />
          <input v-model="row.签字" placeholder="签字" />
          <input v-model="row.标签" :disabled="row.弃权" placeholder="评审标签，如 中风险" />
          <label class="fb-abstain" title="明确弃权">
            <input v-model="row.弃权" type="checkbox" />弃权
          </label>
          <button v-if="intakeRows.length > 1" class="link" type="button" @click="intakeRows.splice(index, 1)">
            移除
          </button>
        </div>
        <div class="fb-actions">
          <button class="btn ghost" type="button" @click="addIntakeRow">再加一条</button>
          <button class="btn primary" type="submit" :disabled="busy">提交{{ intakeRows.length }}条意见</button>
        </div>
        <ul v-if="intakeResults.length" class="fb-results">
          <li v-for="(item, index) in intakeResults" :key="index" :class="{ bad: !item.ok }">
            {{ item.ok ? '✓' : '✗' }} {{ item.复核人 }}@{{ item.版本 }}：{{ item.message }}
          </li>
        </ul>
      </form>

      <form class="fb-card" @submit.prevent="submitAdoption">
        <h4>训练登记（采用）</h4>
        <div class="fb-form">
          <select v-model="adoptionForm.版本">
            <option v-for="v in versionNames" :key="v" :value="v">{{ v }}</option>
          </select>
          <input v-model="adoptionForm.标签" placeholder="拟采用标签，如 中风险" required />
          <input v-model="adoptionForm.样本编号" placeholder="样本编号，如 TRAI-0001" required />
          <input v-model="adoptionForm.训练员" placeholder="训练员" required />
          <button class="btn primary" type="submit" :disabled="busy">提交训练登记</button>
        </div>
        <p v-if="adoptionMessage" class="fb-message" :class="{ bad: !adoptionOk }">{{ adoptionMessage }}</p>
        <div v-if="adoptionReceipt" class="fb-receipt">
          小票 {{ adoptionReceipt.小票号 }}｜票源：
          {{ adoptionReceipt.票源.map((s) => `${s.复核人}(${s.签字})`).join('、') }}
        </div>
      </form>

      <form class="fb-card" @submit.prevent="submitAdjudication">
        <h4>分歧裁定</h4>
        <div class="fb-form">
          <select v-model="adjudicationForm.版本">
            <option v-for="v in versionNames" :key="v" :value="v">{{ v }}</option>
          </select>
          <input v-model="adjudicationForm.裁定标签" placeholder="裁定标签（须来自分歧标签）" required />
          <input v-model="adjudicationForm.裁定人" placeholder="裁定人" required />
          <input v-model="adjudicationForm.说明" placeholder="裁定说明（可选）" />
          <button class="btn primary" type="submit" :disabled="busy">提交裁定</button>
        </div>
        <p v-if="adjudicationMessage" class="fb-message" :class="{ bad: !adjudicationOk }">
          {{ adjudicationMessage }}
        </p>
      </form>

      <form class="fb-card" @submit.prevent="submitVersion">
        <h4>登记原文版本</h4>
        <div class="fb-form">
          <input v-model="versionForm.版本" placeholder="新版本号，如 V2" required />
          <input v-model="versionForm.说明" placeholder="版本说明（可选）" />
          <button class="btn" type="submit" :disabled="busy">登记版本</button>
        </div>
        <p v-if="versionMessage" class="fb-message" :class="{ bad: !versionOk }">{{ versionMessage }}</p>
      </form>

      <div class="fb-card">
        <h4>小票核对</h4>
        <form class="fb-form" @submit.prevent="queryReceipt">
          <input v-model="receiptQuery" placeholder="小票号，如 RCPT-FEED-0001-01" />
          <button class="btn" type="submit" :disabled="busy">核对小票</button>
        </form>
        <form class="fb-form" @submit.prevent="querySample">
          <input v-model="sampleQuery" placeholder="样本编号，如 TRAI-0001" />
          <button class="btn" type="submit" :disabled="busy">按样本核对票源</button>
        </form>
        <div v-if="receiptResult" class="fb-receipt">
          <p>小票 {{ receiptResult.小票.小票号 }}（{{ receiptResult.文本身份 }}｜{{ receiptResult.小票.版本 }}）</p>
          <p>采用标签：{{ receiptResult.小票.采用标签 }}｜样本：{{ receiptResult.小票.样本编号 }}</p>
          <p>票源：{{ receiptResult.小票.票源.map((s) => `${s.复核人}(${s.签字})`).join('、') }}</p>
        </div>
        <p v-if="receiptError" class="fb-message bad">{{ receiptError }}</p>
      </div>
    </div>

    <div v-if="view" class="fb-rounds">
      <article v-for="round in view.版本" :key="round.版本" class="fb-round">
        <header>
          <strong>{{ round.版本 }}</strong>
          <span class="fb-badge" :class="{ bad: round.未裁定分歧 }">
            {{ round.未裁定分歧 ? '存在未裁定分歧' : '无未裁定分歧' }}
          </span>
        </header>
        <p class="fb-line">
          票数：
          <template v-if="Object.keys(round.票数).length">
            <span v-for="(count, label) in round.票数" :key="label" class="fb-chip">{{ label }}×{{ count }}</span>
          </template>
          <span v-else class="fb-muted">暂无</span>
        </p>
        <p class="fb-line">待收：{{ round.待收.join('、') || '无' }}｜弃权：{{ round.弃权.join('、') || '无' }}</p>
        <p v-if="round.分歧意见.length" class="fb-line bad">
          分歧：{{ round.分歧意见.map((o) => `${o.复核人}投「${o.标签}」`).join('、') }}
        </p>
        <p v-for="adj in round.裁定" :key="adj.序号" class="fb-line">
          裁定：{{ adj.裁定人 }}定为「{{ adj.裁定标签 }}」{{ adj.说明 ? `（${adj.说明}）` : '' }}
        </p>
        <p v-for="rc in round.小票" :key="rc.小票号" class="fb-line">
          小票 {{ rc.小票号 }} → 样本 {{ rc.样本编号 }}｜票源：
          {{ rc.票源.map((s) => `${s.复核人}(${s.签字})`).join('、') }}
        </p>
      </article>
    </div>
    <p v-if="errorMessage" class="error-text">{{ errorMessage }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  adjudicateFeedback,
  checkFeedbackReceipt,
  checkSampleReceipt,
  createEntry,
  intakeFeedbackLabels,
  listEntries,
  loadFeedbackRounds,
  proposeFeedbackAdoption,
  registerFeedbackVersion,
  setFeedbackReviewers,
} from '@/api/backend-service'
import type {
  EntryRow,
  FeedbackRoundsView,
  LabelIntakeItem,
  LabelIntakeResult,
  Receipt,
  ReceiptCheck,
} from '@/data/types'

const entries = ref<EntryRow[]>([])
const selectedId = ref<number>(0)
const view = ref<FeedbackRoundsView | null>(null)
const busy = ref(false)
const errorMessage = ref('')

const createForm = ref({ 纠错编号: '', 原预测项: '', 正确结果: '', 复核人: '', 文本身份: '', 原文版本: '' })
const reviewersInput = ref('')
const versionForm = ref({ 版本: '', 说明: '' })
const adoptionForm = ref({ 版本: '', 标签: '', 样本编号: '', 训练员: '' })
const adjudicationForm = ref({ 版本: '', 裁定标签: '', 裁定人: '', 说明: '' })
const intakeRows = ref<LabelIntakeItem[]>([])
const intakeResults = ref<LabelIntakeResult[]>([])
const adoptionMessage = ref('')
const adoptionOk = ref(false)
const adoptionReceipt = ref<Receipt | null>(null)
const adjudicationMessage = ref('')
const adjudicationOk = ref(false)
const versionMessage = ref('')
const versionOk = ref(false)
const receiptQuery = ref('')
const sampleQuery = ref('')
const receiptResult = ref<ReceiptCheck | null>(null)
const receiptError = ref('')

const versionNames = computed(() => view.value?.版本.map((item) => item.版本) ?? [])

function blankIntakeRow(): LabelIntakeItem {
  return {
    纠错编号: view.value?.纠错编号 ?? '',
    版本: versionNames.value[0] ?? 'V1',
    复核人: '',
    签字: '',
    标签: '',
    弃权: false,
  }
}

function addIntakeRow() {
  intakeRows.value.push(blankIntakeRow())
}

async function reloadEntries(keepSelection = true) {
  const payload = await listEntries('feedback')
  entries.value = payload.items
  if (!keepSelection || !entries.value.some((item) => Number(item.id) === selectedId.value)) {
    selectedId.value = entries.value.length ? Number(entries.value[0].id) : 0
  }
}

async function reloadView() {
  view.value = selectedId.value ? await loadFeedbackRounds(selectedId.value) : null
  if (view.value && !intakeRows.value.length) addIntakeRow()
}

async function run(task: () => Promise<void>) {
  busy.value = true
  errorMessage.value = ''
  try {
    await task()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    busy.value = false
  }
}

async function submitCreate() {
  await run(async () => {
    const result = await createEntry('feedback', { ...createForm.value })
    if (!result.ok) throw new Error(result.message)
    createForm.value = { 纠错编号: '', 原预测项: '', 正确结果: '', 复核人: '', 文本身份: '', 原文版本: '' }
    await reloadEntries(false)
  })
}

async function submitReviewers() {
  await run(async () => {
    const result = await setFeedbackReviewers(selectedId.value, reviewersInput.value)
    if (!result.ok) throw new Error(result.message)
    reviewersInput.value = ''
    await reloadView()
  })
}

async function submitVersion() {
  await run(async () => {
    const result = await registerFeedbackVersion(selectedId.value, versionForm.value.版本, versionForm.value.说明)
    versionOk.value = result.ok
    versionMessage.value = result.message
    if (result.ok) versionForm.value = { 版本: '', 说明: '' }
    await reloadView()
  })
}

async function submitIntake() {
  await run(async () => {
    const items = intakeRows.value.map((row) => ({ ...row, 纠错编号: view.value?.纠错编号 ?? row.纠错编号 }))
    const result = await intakeFeedbackLabels(items)
    intakeResults.value = ((result.entry?.items as LabelIntakeResult[]) ?? [])
    if (!result.ok && !intakeResults.value.length) throw new Error(result.message)
    intakeRows.value = [blankIntakeRow()]
    await reloadView()
  })
}

async function submitAdoption() {
  await run(async () => {
    const result = await proposeFeedbackAdoption(selectedId.value, { ...adoptionForm.value })
    adoptionOk.value = result.ok
    adoptionMessage.value = result.message
    adoptionReceipt.value = (result.entry?.小票 as Receipt) ?? null
    await reloadView()
  })
}

async function submitAdjudication() {
  await run(async () => {
    const result = await adjudicateFeedback(selectedId.value, { ...adjudicationForm.value })
    adjudicationOk.value = result.ok
    adjudicationMessage.value = result.message
    await reloadView()
  })
}

async function queryReceipt() {
  receiptResult.value = null
  receiptError.value = ''
  await run(async () => {
    receiptResult.value = await checkFeedbackReceipt(receiptQuery.value.trim())
  })
  if (errorMessage.value) {
    receiptError.value = errorMessage.value
    errorMessage.value = ''
  }
}

async function querySample() {
  receiptResult.value = null
  receiptError.value = ''
  await run(async () => {
    const checked = await checkSampleReceipt(sampleQuery.value.trim())
    receiptResult.value = { 小票: checked.小票, 纠错编号: checked.纠错编号, 文本身份: checked.文本身份 }
  })
  if (errorMessage.value) {
    receiptError.value = errorMessage.value
    errorMessage.value = ''
  }
}

watch(selectedId, () => {
  intakeRows.value = []
  intakeResults.value = []
  adoptionReceipt.value = null
  adoptionMessage.value = ''
  adjudicationMessage.value = ''
  versionMessage.value = ''
  void run(reloadView)
})

onMounted(() => {
  void run(async () => {
    await reloadEntries(false)
    await reloadView()
  })
})
</script>
