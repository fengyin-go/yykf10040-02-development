<template>
  <section class="page" data-module="shift_board">
    <header class="page-head">
      <div>
        <h2>当班处置看板</h2>
        <p class="page-desc">按班次展示待接与在办事项，两侧实际封护状态同时列出，另一班据此落实封护或继续通行。</p>
      </div>
      <div class="page-actions">
        <div class="shift-switch" data-testid="shift-switch">
          <button
            v-for="item in SHIFTS"
            :key="item"
            type="button"
            class="btn"
            :class="{ primary: shift === item }"
            :data-testid="`shift-${item}`"
            @click="switchShift(item)"
          >
            {{ item }}
          </button>
        </div>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>

    <div class="stat-row">
      <article class="stat-card"><span class="stat-label">待接回执</span><strong class="stat-value">{{ board.统计?.待接数 ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">临时措施在办</span><strong class="stat-value">{{ board.统计?.临时措施在办数 ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">恢复防护在办</span><strong class="stat-value">{{ board.统计?.恢复防护在办数 ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">整改在办</span><strong class="stat-value">{{ board.统计?.整改在办数 ?? 0 }}</strong></article>
    </div>

    <div class="board-actions">
      <button class="btn primary" data-testid="open-measure" type="button" @click="openMeasureModal">从隐患生成临时措施</button>
      <button class="btn primary" data-testid="open-restore" type="button" @click="openRestoreModal">发起恢复防护（不预选封侧）</button>
      <button class="btn" data-testid="open-patrol" type="button" @click="openPatrolModal">巡查确认（东西侧可隔开）</button>
      <button class="btn ghost" type="button" @click="reload">刷新看板</button>
    </div>

    <!-- 当班隐患：安全员据此生成临时措施 -->
    <h3 class="board-section-title">当班隐患（生成临时措施的来源）</h3>
    <div class="table-scroll"><table class="data-table" data-testid="hazard-table">
      <thead><tr><th>id</th><th>登记编号</th><th>检查部位</th><th>隐患描述</th><th>当班班次</th><th>状态</th></tr></thead>
      <tbody>
        <tr v-for="row in board.当班隐患" :key="String(row.id)" :data-testid="`hazard-${row.id}`">
          <td>{{ row.id }}</td><td>{{ row.登记编号 }}</td><td>{{ row.检查部位 }}</td>
          <td class="cell-narrow">{{ row.隐患描述 }}</td><td>{{ row.当班班次 }}</td><td>{{ row.状态 }}</td>
        </tr>
        <tr v-if="!board.当班隐患?.length"><td colspan="6" class="empty-state">本班暂无当班隐患</td></tr>
      </tbody>
    </table></div>

    <!-- 两侧实际封护状态 -->
    <h3 class="board-section-title">部位两侧实际封护状态</h3>
    <div class="table-scroll"><table class="data-table" data-testid="guard-status-table">
      <thead>
        <tr><th>通道部位</th><th>单据编号</th><th>处置方式</th><th>东侧实际封护</th><th>东侧通行</th><th>西侧实际封护</th><th>西侧通行</th><th>隔离维持人</th><th>单据状态</th></tr>
      </thead>
      <tbody>
        <tr v-for="(guard, site) in board.部位封护状态" :key="site" :data-testid="`guard-${site}`">
          <td>{{ site }}</td>
          <td>{{ guard.单据编号 }}</td>
          <td>{{ guard.处置方式 || '—' }}</td>
          <td :class="guardClass(guard.东侧实际封护)">{{ guard.东侧实际封护 || '—' }}</td>
          <td :class="guardClass(guard.东侧通行状态)">{{ guard.东侧通行状态 || '—' }}</td>
          <td :class="guardClass(guard.西侧实际封护)">{{ guard.西侧实际封护 || '—' }}</td>
          <td :class="guardClass(guard.西侧通行状态)">{{ guard.西侧通行状态 || '—' }}</td>
          <td>{{ guard.隔离维持人 || '—' }}</td>
          <td>{{ guard.单据状态 }}</td>
        </tr>
        <tr v-if="!Object.keys(board.部位封护状态 || {}).length">
          <td colspan="9" class="empty-state">暂无已落地的封护记录</td>
        </tr>
      </tbody>
    </table></div>

    <!-- 待接事项 -->
    <h3 class="board-section-title">待接事项（交班接收回执）</h3>
    <div class="table-scroll"><table class="data-table" data-testid="handover-table">
      <thead><tr><th>回执编号</th><th>通道部位</th><th>交班班次</th><th>接班班次</th><th>交班事项</th><th>东侧通行</th><th>西侧通行</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="row in board.待接事项" :key="String(row.id)" :data-testid="`handover-${row.id}`">
          <td>{{ row.回执编号 }}</td><td>{{ row.通道部位 }}</td><td>{{ row.交班班次 }}</td><td>{{ row.接班班次 }}</td>
          <td class="cell-narrow">{{ row.交班事项 }}</td><td>{{ row.东侧通行状态 || '—' }}</td><td>{{ row.西侧通行状态 || '—' }}</td>
          <td>{{ row.状态 }}</td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`view-handover-${row.id}`" @click="openHandoverView(Number(row.id))">接班视图</button>
            <button class="link" type="button" :data-testid="`accept-handover-${row.id}`" @click="openAcceptModal(Number(row.id))">接班接收</button>
          </td>
        </tr>
        <tr v-if="!board.待接事项?.length"><td colspan="9" class="empty-state">本班暂无待接回执</td></tr>
      </tbody>
    </table></div>

    <!-- 在办临时措施 -->
    <h3 class="board-section-title">在办临时措施</h3>
    <div class="table-scroll"><table class="data-table" data-testid="measure-table">
      <thead><tr><th>措施编号</th><th>通道部位</th><th>措施内容</th><th>责任班组</th><th>领取回执</th><th>核查结论</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="row in board.在办临时措施" :key="String(row.id)" :data-testid="`measure-${row.id}`">
          <td>{{ row.措施编号 }}</td><td>{{ row.通道部位 }}</td><td class="cell-narrow">{{ row.措施内容 }}</td>
          <td>{{ row.责任班组 || '—' }}</td><td>{{ row.领取回执编号 || '—' }}</td><td class="cell-narrow">{{ row.核查结论 || '—' }}</td><td>{{ row.状态 }}</td>
          <td class="row-actions">
            <button v-if="row.状态 === '待领取'" class="link" type="button" :data-testid="`claim-measure-${row.id}`" @click="openClaimMeasureModal(row)">领取核查</button>
            <button v-if="row.状态 === '待核查'" class="link" type="button" :data-testid="`check-measure-${row.id}`" @click="openCheckMeasureModal(row)">提交核查</button>
          </td>
        </tr>
        <tr v-if="!board.在办临时措施?.length"><td colspan="8" class="empty-state">暂无在办临时措施</td></tr>
      </tbody>
    </table></div>

    <!-- 在办恢复防护 -->
    <h3 class="board-section-title">在办恢复防护</h3>
    <div class="table-scroll"><table class="data-table" data-testid="restore-table">
      <thead><tr><th>单据编号</th><th>通道部位</th><th>发起原因</th><th>处置方式</th><th>东/西封护</th><th>补传照片</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="row in board.在办恢复防护" :key="String(row.id)" :data-testid="`restore-${row.id}`">
          <td>{{ row.单据编号 }}</td><td>{{ row.通道部位 }}</td><td class="cell-narrow">{{ row.发起原因 }}</td>
          <td>{{ row.处置方式 || '待现场确定' }}</td>
          <td>{{ row.东侧实际封护 || '—' }} / {{ row.西侧实际封护 || '—' }}</td>
          <td>{{ row.补传照片编号 || '—' }}</td><td>{{ row.状态 }}</td>
          <td class="row-actions">
            <button v-if="row.状态 === '待派单'" class="link" type="button" :data-testid="`dispatch-${row.id}`" @click="openDispatchModal(row)">派单处置</button>
            <button v-if="row.状态 === '待处置'" class="link" type="button" :data-testid="`guard-${row.id}`" @click="openGuardModal(row)">提交封护</button>
            <button v-if="row.状态 === '待复查'" class="link" type="button" :data-testid="`finish-${row.id}`" @click="openFinishModal(row)">复查办结</button>
          </td>
        </tr>
        <tr v-if="!board.在办恢复防护?.length"><td colspan="8" class="empty-state">暂无在办恢复防护</td></tr>
      </tbody>
    </table></div>

    <!-- 在办整改记录 -->
    <h3 class="board-section-title">在办整改记录</h3>
    <div class="table-scroll"><table class="data-table" data-testid="rectify-table">
      <thead><tr><th>登记编号</th><th>整改事项</th><th>通道部位</th><th>复核侧别</th><th>关联措施</th><th>复核结果</th><th>责任班组</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="row in board.在办整改记录" :key="String(row.id)" :data-testid="`rectify-${row.id}`">
          <td>{{ row.登记编号 }}</td><td class="cell-narrow">{{ row.整改事项 }}</td><td>{{ row.通道部位 }}</td>
          <td>{{ row.复核侧别 || '—' }}</td><td>{{ row.关联措施编号 || '—' }}</td><td>{{ row.复核结果 || '—' }}</td>
          <td>{{ row.责任班组 }}</td><td>{{ row.状态 }}</td>
          <td class="row-actions">
            <button v-if="row.状态 === '草稿'" class="link" type="button" :data-testid="`claim-rectify-${row.id}`" @click="openClaimRectifyModal(row)">领取复核</button>
            <button v-if="row.状态 === '待确认'" class="link" type="button" :data-testid="`confirm-rectify-${row.id}`" @click="openConfirmRectifyModal(row)">确认整改</button>
          </td>
        </tr>
        <tr v-if="!board.在办整改记录?.length"><td colspan="9" class="empty-state">暂无在办整改记录</td></tr>
      </tbody>
    </table></div>

    <!-- 接班视图弹窗 -->
    <div v-if="handoverView" class="modal-backdrop" data-testid="handover-view-modal">
      <div class="modal modal-wide">
        <h3>接班视图 · {{ handoverView.回执?.回执编号 }}</h3>
        <dl class="view-grid">
          <dt>交班/接班班次</dt><dd>{{ handoverView.接班视图?.交班班次 }} → {{ handoverView.接班视图?.接班班次 }}</dd>
          <dt>通道部位</dt><dd>{{ handoverView.接班视图?.通道部位 }}</dd>
          <dt>东侧通行状态</dt><dd :class="guardClass(handoverView.接班视图?.东侧通行状态)">{{ handoverView.接班视图?.东侧通行状态 }}</dd>
          <dt>西侧通行状态</dt><dd :class="guardClass(handoverView.接班视图?.西侧通行状态)">{{ handoverView.接班视图?.西侧通行状态 }}</dd>
          <dt>封护状态说明</dt><dd>{{ handoverView.接班视图?.封护状态说明 }}</dd>
        </dl>
        <div v-if="handoverView.部位封护状态" class="side-cards">
          <div class="side-card"><span>东侧实际封护</span><strong :class="guardClass(handoverView.部位封护状态.东侧实际封护)">{{ handoverView.部位封护状态.东侧实际封护 || '—' }}</strong></div>
          <div class="side-card"><span>西侧实际封护</span><strong :class="guardClass(handoverView.部位封护状态.西侧实际封护)">{{ handoverView.部位封护状态.西侧实际封护 || '—' }}</strong></div>
        </div>
        <h4>同部位待办</h4>
        <p class="modal-sub">临时措施 {{ handoverView.关联临时措施?.length }} 条 · 恢复防护 {{ handoverView.关联恢复防护?.length }} 条 · 整改记录 {{ handoverView.关联整改记录?.length }} 条</p>
        <div class="page-actions"><button class="btn primary" type="button" @click="handoverView = null">关闭</button></div>
      </div>
    </div>

    <!-- 通用动作弹窗 -->
    <div v-if="activeModal" class="modal-backdrop" :data-testid="`modal-${activeModal.kind}`">
      <form class="modal" @submit.prevent="submitModal">
        <h3>{{ activeModal.title }}</h3>
        <p v-if="activeModal.hint" class="modal-sub">{{ activeModal.hint }}</p>
        <label v-for="field in activeModal.fields" :key="field.name" class="create-field">
          <span>{{ field.label }}</span>
          <select v-if="field.options" v-model="modalValues[field.name]" :data-testid="`field-${field.name}`">
            <option value="" disabled>请选择</option>
            <option v-for="opt in field.options" :key="opt" :value="opt">{{ opt }}</option>
          </select>
          <input v-else v-model="modalValues[field.name]" :data-testid="`field-${field.name}`" :placeholder="field.placeholder || ''" />
        </label>
        <p v-if="modalError" class="error-text">{{ modalError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="activeModal = null">取消</button>
          <button class="btn primary" data-testid="modal-submit" type="submit" :disabled="submitting">{{ submitting ? '提交中…' : '确认' }}</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { boardPost, loadBoard, loadHandoverView, runAction } from '@/api/backend-service'
import type { BoardData } from '@/api/backend-service'

const SHIFTS = ['夜班', '白班'] as const
const SITES = ['三区通道S5', '相邻卸料口S6']

type FieldDef = { name: string; label: string; options?: string[]; placeholder?: string }
type GuardBrief = {
  单据编号?: string
  处置方式?: string
  东侧实际封护?: string
  西侧实际封护?: string
  东侧通行状态?: string
  西侧通行状态?: string
  单据状态?: string
  隔离维持人?: string
}
type HandoverViewData = {
  回执: { 回执编号?: string }
  接班视图: {
    交班班次?: string
    接班班次?: string
    通道部位?: string
    东侧通行状态?: string
    西侧通行状态?: string
    封护状态说明?: string
  }
  部位封护状态: GuardBrief | null
  关联临时措施: unknown[]
  关联恢复防护: unknown[]
  关联整改记录: unknown[]
}
type ModalDef = {
  kind: string
  title: string
  hint?: string
  fields: FieldDef[]
  submit: (values: Record<string, string>) => Promise<{ ok: boolean; message: string }>
}

const shift = ref<string>('夜班')
const board = ref<BoardData>({
  班次: '夜班', 通道部位: '全部', 待接事项: [], 在办临时措施: [], 在办恢复防护: [],
  在办整改记录: [], 部位封护状态: {}, 当班隐患: [], 统计: {},
})
const errorMessage = ref('')
const activeModal = ref<ModalDef | null>(null)
const modalValues = ref<Record<string, string>>({})
const modalError = ref('')
const submitting = ref(false)
const handoverView = ref<HandoverViewData | null>(null)

function guardClass(value: unknown): string {
  const text = String(value ?? '')
  if (text.includes('封闭') || text.includes('禁止')) return 'guard-blocked'
  if (text.includes('通行') && !text.includes('禁止')) return 'guard-open'
  return ''
}

async function reload() {
  errorMessage.value = ''
  try {
    board.value = await loadBoard(shift.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '看板读取失败'
  }
}

function switchShift(next: string) {
  shift.value = next
  void reload()
}

function openModal(modal: ModalDef, defaults: Record<string, string> = {}) {
  modalError.value = ''
  modalValues.value = { ...defaults }
  activeModal.value = modal
}

async function submitModal() {
  if (!activeModal.value) return
  submitting.value = true
  modalError.value = ''
  try {
    const result = await activeModal.value.submit(modalValues.value)
    if (!result.ok) {
      modalError.value = result.message
      return
    }
    activeModal.value = null
    await reload()
  } catch (error) {
    modalError.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    submitting.value = false
  }
}

// ---- 看板发起类 ----
function openMeasureModal() {
  openModal({
    kind: 'measure', title: '从当班隐患生成临时措施',
    hint: '选择来源当班隐患，措施将进入待领取，班组凭回执领取核查。',
    fields: [
      { name: 'safety_id', label: '来源当班隐患 id', placeholder: '如 102' },
      { name: '发起班次', label: '发起班次', options: [...SHIFTS] },
      { name: '措施内容', label: '措施内容', placeholder: '如 围挡复位并设路口隔离' },
      { name: '责任班组', label: '责任班组（可空）' },
      { name: '封护方式', label: '封护方式（可空）' },
    ],
    submit: async (values) => boardPost('measures', values),
  }, { 发起班次: shift.value })
}

function openRestoreModal() {
  openModal({
    kind: 'restore', title: '发起恢复防护',
    hint: '发起时不预选封闭侧别和处置方式，封护由现场处置后回填。',
    fields: [
      { name: '通道部位', label: '通道部位', options: SITES },
      { name: '发起班次', label: '发起班次', options: [...SHIFTS] },
      { name: '发起原因', label: '发起原因', placeholder: '如 夜班补传照片显示东侧盖板下空槽' },
    ],
    submit: async (values) => boardPost('restores', values),
  }, { 发起班次: shift.value, 通道部位: '三区通道S5' })
}

function openPatrolModal() {
  openModal({
    kind: 'patrol', title: '巡查确认（东西侧可隔开）',
    hint: '巡查员到场确认西侧可与东侧隔开，留痕到同部位安全检查。',
    fields: [
      { name: '通道部位', label: '通道部位', options: SITES },
      { name: '巡查员', label: '巡查员' },
      { name: '班次', label: '班次', options: [...SHIFTS] },
      { name: '说明', label: '说明（可空）' },
    ],
    submit: async (values) => boardPost('patrol', values),
  }, { 班次: shift.value, 通道部位: '三区通道S5' })
}

// ---- 回执 ----
function openAcceptModal(id: number) {
  openModal({
    kind: 'accept', title: `接班接收回执 #${id}`,
    fields: [{ name: '接班人', label: '接班人' }],
    submit: async (values) => runAction('handover', id, '接班接收', values),
  })
}

async function openHandoverView(id: number) {
  try {
    handoverView.value = await loadHandoverView<HandoverViewData>(id)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '接班视图读取失败'
  }
}

// ---- 临时措施 ----
function openClaimMeasureModal(row: Record<string, unknown>) {
  openModal({
    kind: 'claim-measure', title: `领取临时措施核查 ${row.措施编号}`,
    hint: '必须凭本部位、本班已接班的交班接收回执。',
    fields: [
      { name: 'handover_id', label: '交班接收回执 id', placeholder: '如 2' },
      { name: '责任班组', label: '责任班组' },
    ],
    submit: async (values) => runAction('temp_measure', Number(row.id), '领取核查', values),
  })
}

function openCheckMeasureModal(row: Record<string, unknown>) {
  openModal({
    kind: 'check-measure', title: `提交临时措施核查 ${row.措施编号}`,
    fields: [
      { name: '核查结论', label: '核查结论' },
      { name: '东侧核查结论', label: '东侧核查结论' },
      { name: '西侧核查结论', label: '西侧核查结论' },
      { name: '东侧通行状态', label: '东侧通行状态', options: ['可通行', '禁止通行'] },
      { name: '西侧通行状态', label: '西侧通行状态', options: ['可通行', '禁止通行'] },
    ],
    submit: async (values) => runAction('temp_measure', Number(row.id), '提交核查', values),
  })
}

// ---- 恢复防护 ----
function openDispatchModal(row: Record<string, unknown>) {
  openModal({
    kind: 'dispatch', title: `恢复防护派单 ${row.单据编号}`,
    hint: '凭本部位已接班回执和本部位补传照片派单；相邻部位照片不能解除本部位围挡，同照片不得重复派单。',
    fields: [
      { name: 'handover_id', label: '交班接收回执 id' },
      { name: '补传照片编号', label: '补传照片编号', placeholder: '如 PHOT-S5-N01' },
    ],
    submit: async (values) => runAction('guard_restore', Number(row.id), '派单处置', values),
  })
}

function openGuardModal(row: Record<string, unknown>) {
  openModal({
    kind: 'guard', title: `提交实际封护 ${row.单据编号}`,
    hint: '单侧封闭仅封东侧保西侧通行，须有隔离维持人；整段封闭须先撤走通行班组。任一侧通行前须有该侧实地复核通过。',
    fields: [
      { name: '处置方式', label: '处置方式', options: ['单侧封闭', '整段封闭'] },
      { name: '东侧实际封护', label: '东侧实际封护', options: ['封闭', '通行'] },
      { name: '西侧实际封护', label: '西侧实际封护', options: ['封闭', '通行'] },
      { name: '隔离维持人', label: '隔离维持人（单侧封闭必填）' },
      { name: '通行班组撤离说明', label: '通行班组撤离说明（整段封闭必填）' },
      { name: '封护说明', label: '封护说明（可空）' },
    ],
    submit: async (values) => runAction('guard_restore', Number(row.id), '提交封护', values),
  }, { 处置方式: '单侧封闭', 东侧实际封护: '封闭', 西侧实际封护: '通行' })
}

function openFinishModal(row: Record<string, unknown>) {
  openModal({
    kind: 'finish', title: `复查办结 ${row.单据编号}`,
    hint: '分侧复核结论同步安全检查；通行侧复查不通过将强制回退为封闭。',
    fields: [
      { name: '东侧复核结论', label: '东侧复核结论', options: ['复核通过', '已整改', '未通过'] },
      { name: '西侧复核结论', label: '西侧复核结论', options: ['复核通过', '已整改', '未通过'] },
      { name: '复查人', label: '复查人' },
      { name: '复查说明', label: '复查说明（可空）' },
    ],
    submit: async (values) => runAction('guard_restore', Number(row.id), '复查办结', values),
  })
}

// ---- 整改记录 ----
function openClaimRectifyModal(row: Record<string, unknown>) {
  openModal({
    kind: 'claim-rectify', title: `整改记录领取复核 ${row.登记编号}`,
    hint: '凭交班接收回执领取本次临时措施复核，部位与班次必须一致。',
    fields: [
      { name: 'handover_id', label: '交班接收回执 id' },
      { name: '关联措施编号', label: '关联临时措施编号', placeholder: '如 TEMP-0002' },
    ],
    submit: async (values) => runAction('rectify', Number(row.id), '领取复核', values),
  })
}

function openConfirmRectifyModal(row: Record<string, unknown>) {
  openModal({
    kind: 'confirm-rectify', title: `确认整改（分侧实地复核） ${row.登记编号}`,
    fields: [
      { name: '复核侧别', label: '复核侧别', options: ['东侧', '西侧'] },
      { name: '复核结果', label: '复核结果', options: ['复核通过', '已整改', '未通过'] },
      { name: '复查说明', label: '复查说明（可空）' },
    ],
    submit: async (values) => runAction('rectify', Number(row.id), '确认整改', values),
  }, { 复核侧别: String(row.复核侧别 || '东侧') })
}

onMounted(reload)
</script>
