<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="openAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="actionContext" class="modal-backdrop" data-testid="action-modal">
      <form class="modal" @submit.prevent="submitAction">
        <h3>{{ actionContext.action }} · {{ meta.entity }} #{{ actionContext.row.id }}</h3>
        <p v-if="actionFields(actionContext.action).length === 0" class="modal-sub">该动作无需补充信息，确认后直接执行。</p>
        <label v-for="field in actionFields(actionContext.action)" :key="field.name" class="create-field">
          <span>{{ field.label }}</span>
          <select v-if="field.options" v-model="actionValues[field.name]" :data-testid="`action-field-${field.name}`">
            <option value="" disabled>请选择</option>
            <option v-for="opt in field.options" :key="opt" :value="opt">{{ opt }}</option>
          </select>
          <input v-else v-model="actionValues[field.name]" :data-testid="`action-field-${field.name}`" :placeholder="field.placeholder || ''" />
        </label>
        <p v-if="actionError" class="error-text">{{ actionError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="actionContext = null">取消</button>
          <button class="btn primary" data-testid="action-submit" type="submit" :disabled="actionLoading">
            {{ actionLoading ? '提交中…' : '确认执行' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

// 需要补充载荷的动作字段配置；未列出的动作按原逻辑直接执行。
const ACTION_FIELDS: Record<string, { name: string; label: string; options?: string[]; placeholder?: string }[]> = {
  接班接收: [{ name: '接班人', label: '接班人' }],
  领取核查: [
    { name: 'handover_id', label: '交班接收回执 id', placeholder: '如 2' },
    { name: '责任班组', label: '责任班组' },
  ],
  提交核查: [
    { name: '核查结论', label: '核查结论' },
    { name: '东侧通行状态', label: '东侧通行状态', options: ['可通行', '禁止通行'] },
    { name: '西侧通行状态', label: '西侧通行状态', options: ['可通行', '禁止通行'] },
  ],
  派单处置: [
    { name: 'handover_id', label: '交班接收回执 id' },
    { name: '补传照片编号', label: '补传照片编号', placeholder: '如 PHOT-S5-N01' },
  ],
  提交封护: [
    { name: '处置方式', label: '处置方式', options: ['单侧封闭', '整段封闭'] },
    { name: '东侧实际封护', label: '东侧实际封护', options: ['封闭', '通行'] },
    { name: '西侧实际封护', label: '西侧实际封护', options: ['封闭', '通行'] },
    { name: '隔离维持人', label: '隔离维持人（单侧封闭必填）' },
    { name: '通行班组撤离说明', label: '通行班组撤离说明（整段封闭必填）' },
  ],
  复查办结: [
    { name: '东侧复核结论', label: '东侧复核结论', options: ['复核通过', '已整改', '未通过'] },
    { name: '西侧复核结论', label: '西侧复核结论', options: ['复核通过', '已整改', '未通过'] },
    { name: '复查人', label: '复查人' },
  ],
  领取复核: [
    { name: 'handover_id', label: '交班接收回执 id' },
    { name: '关联措施编号', label: '关联临时措施编号' },
  ],
  确认整改: [
    { name: '复核侧别', label: '复核侧别', options: ['东侧', '西侧'] },
    { name: '复核结果', label: '复核结果', options: ['复核通过', '已整改', '未通过'] },
  ],
}

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

const actionContext = ref<{ action: string; row: EntryRow } | null>(null)
const actionValues = ref<Record<string, string>>({})
const actionError = ref('')
const actionLoading = ref(false)

function actionFields(action: string) {
  return ACTION_FIELDS[action] ?? []
}

function openAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  actionError.value = ''
  actionValues.value = {}
  actionContext.value = { action, row }
  // 无需补充字段的动作直接执行，保持原有模块的一键操作体验。
  if (actionFields(action).length === 0) {
    void submitAction()
  }
}

async function submitAction() {
  if (!actionContext.value) return
  actionLoading.value = true
  actionError.value = ''
  const { action, row } = actionContext.value
  try {
    const result = await applyAction(meta.key, Number(row.id), action, actionValues.value)
    if (!result.ok) {
      actionError.value = result.message
      return
    }
    actionContext.value = null
    await reload()
  } catch (error) {
    actionError.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    actionLoading.value = false
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
