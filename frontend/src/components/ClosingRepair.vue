<template>
  <div class="closing-repair">
    <button class="btn btn-outline" :disabled="session.offline || busy" :aria-expanded="opened" @click="toggle">
      {{ opened ? t('Hide closing repairs') : t('Resolve price or valuation issue') }}
    </button>
    <section v-if="opened" class="repair-panel" :aria-label="t('Closing repairs')">
      <SellingPricePolicy />
      <div class="valuation-form">
        <h3>{{ t('Correct an item valuation') }}</h3>
        <p>{{ t('Use only when the recorded cost is wrong. This creates a backdated Stock Reconciliation before the first affected sale, keeps the historical quantity and changes stock value and accounts. Later stock entries may need ERPNext reposting.') }}</p>
        <p>{{ t('Enter the verified cost per stock unit. Do not lower the cost just to pass validation. A last purchase rate issue needs its purchase record reviewed.') }}</p>
        <p v-if="loading" role="status">{{ t('Loading…') }}</p>
        <template v-else-if="context">
          <p v-if="!context.can_create" class="muted">{{ t('Stock adjustment and Stock Reconciliation create access are required.') }}</p>
          <template v-else>
            <label class="repair-field">{{ t('Item and warehouse from unposted sales') }}
              <select v-model="selected" :disabled="busy || !!draft" @change="preview = null">
                <option value="">{{ t('Select an item') }}</option>
                <option v-for="(item, i) in context.items" :key="i" :value="String(i)">{{ item.item_name }} · {{ item.item_code }} · {{ item.warehouse }}</option>
              </select>
            </label>
            <button class="btn btn-outline btn-sm" :disabled="!target || busy || !!draft || session.offline" @click="loadPreview">{{ t('Check historical valuation') }}</button>
            <template v-if="preview">
              <dl class="valuation-review">
                <dt>{{ t('Posting date and time') }}</dt><dd>{{ preview.posting_date }} {{ preview.posting_time }}</dd>
                <dt>{{ t('Quantity kept') }}</dt><dd>{{ preview.qty }} {{ preview.stock_uom }}</dd>
                <dt>{{ t('Recorded valuation per stock unit') }}</dt><dd>{{ money(preview.valuation_rate, context.currency) }}</dd>
                <dt>{{ t('Lowest net selling price per stock unit') }}</dt><dd>{{ money(preview.selling_rate, context.currency) }}</dd>
              </dl>
              <p v-if="preview.qty <= 0" class="repair-error">{{ t('No positive stock at this date. Review the incoming stock in ERPNext first.') }}</p>
              <label class="repair-field">{{ t('Correct valuation per stock unit') }}
                <input v-model="rate" inputmode="decimal" type="text" :disabled="busy || !!draft" />
              </label>
              <label class="repair-field">{{ t('Reason') }}<textarea v-model="reason" maxlength="500" :disabled="busy || !!draft" /></label>
              <p v-if="validRate">{{ t('Stock value change') }}: <b>{{ money(preview.qty * (parsedRate - preview.valuation_rate), context.currency) }}</b></p>
              <button v-if="!draft" class="btn btn-outline" :disabled="busy || session.offline || !validRate || preview.qty <= 0 || !reason.trim()" @click="createDraft">{{ t('Create correction draft') }}</button>
            </template>
          </template>
        </template>
        <template v-if="draft">
          <p role="status">{{ draft.docstatus === 1 ? t('Valuation correction submitted') : t('Correction draft ready for review') }}: <a :href="`/app/stock-reconciliation/${encodeURIComponent(draft.name)}`" target="_blank" rel="noopener">{{ draft.name }}</a></p>
          <p>{{ t('Review this entry before submitting. Posting may trigger stock and accounting reposting; wait for ERPNext to finish before retrying the close.') }}</p>
          <button v-if="draft.docstatus === 0 && context.can_submit" class="btn btn-primary" :disabled="busy || session.offline" @click="submitDraft">{{ t('Submit valuation correction') }}</button>
          <p v-else-if="draft.docstatus === 0" class="muted">{{ t('Ask an authorized stock approver to submit this draft in ERPNext.') }}</p>
          <button v-if="draft.docstatus === 1" class="btn btn-outline btn-sm" :disabled="busy" @click="reset">{{ t('Check another item') }}</button>
        </template>
      </div>
      <button class="btn btn-primary" :disabled="busy || session.offline || !context" @click="retry">{{ busy ? t('Working…') : t('Check and retry closing') }}</button>
      <p v-if="notice" role="status">{{ notice }}</p>
      <p v-if="error" class="repair-error" role="alert">{{ error }}</p>
    </section>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import SellingPricePolicy from './SellingPricePolicy.vue'
import { call } from '../api'
import { t } from '../i18n'
import { money, parseMoney } from '../format'
import { useSessionStore } from '../stores/session'
const props = defineProps({ sessionName: { type: String, required: true } })
const session = useSessionStore()
const opened = ref(false), loading = ref(false), busy = ref(false), context = ref(null), selected = ref(''), preview = ref(null)
const rate = ref(''), reason = ref(''), draft = ref(null), error = ref(''), notice = ref('')
const target = computed(() => selected.value === '' ? null : context.value?.items[Number(selected.value)])
const parsedRate = computed(() => parseMoney(rate.value))
const validRate = computed(() => Number.isFinite(parsedRate.value) && parsedRate.value > 0 && preview.value && Math.abs(parsedRate.value - preview.value.valuation_rate) > 0.000001)
async function run(work) {
  if (busy.value || session.offline) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try { await work() } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
async function toggle() {
  opened.value = !opened.value
  if (!opened.value || context.value) return
  loading.value = true
  await run(async () => { context.value = await call('esafepos.api.closing_repairs.repair_context', { session: props.sessionName }) })
  loading.value = false
}
async function loadPreview() {
  await run(async () => {
    preview.value = await call('esafepos.api.closing_repairs.valuation_preview', { session: props.sessionName, item_code: target.value.item_code, warehouse: target.value.warehouse })
    rate.value = ''
  })
}
async function createDraft() {
  await run(async () => {
    draft.value = await call('esafepos.api.closing_repairs.create_valuation_correction', {
      session: props.sessionName, item_code: preview.value.item_code, warehouse: preview.value.warehouse,
      posting_date: preview.value.posting_date, posting_time: preview.value.posting_time, valuation_rate: parsedRate.value,
      expected_qty: preview.value.qty, expected_rate: preview.value.valuation_rate, reason: reason.value.trim(),
    })
  })
}
async function submitDraft() {
  await run(async () => { draft.value = await call('esafepos.api.closing_repairs.submit_valuation_correction', { session: props.sessionName, name: draft.value.name }) })
}
async function retry() {
  await run(async () => {
    const method = context.value.status === 'Open' ? 'retry_days' : 'retry_closing'
    await call(`esafepos.api.register.${method}`, { session: props.sessionName })
    notice.value = t('Closing retry queued. The register status updates automatically.')
  })
}
function reset() { draft.value = null; preview.value = null; selected.value = ''; reason.value = '' }
</script>

<style scoped>
.closing-repair { margin-top: 14px; }
.repair-panel, .valuation-form { display: grid; gap: 12px; }
.repair-panel { margin-top: 12px; padding-top: 14px; border-top: 1px solid var(--border); }
.valuation-form { border-top: 1px solid var(--border); padding-top: 16px; }
h3, p { margin: 0; }
h3 { font-size: 15px; }
.repair-field { display: grid; gap: 5px; }
input, select, textarea { width: 100%; min-width: 0; }
textarea { min-height: 70px; }
button { justify-self: start; max-width: 100%; white-space: normal; }
.valuation-review { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 6px 14px; margin: 0; }
dt { color: var(--text-muted); }
dd { margin: 0; overflow-wrap: anywhere; }
a { color: var(--brand-dark); }
.repair-error { color: var(--red); }
@media (max-width: 540px) { .valuation-review { grid-template-columns: 1fr; } dd { margin-bottom: 7px; } }
</style>
