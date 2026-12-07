<template>
  <section class="inventory-workspace">
    <header class="iv-heading">
      <div><h1>{{ t('Inventory dashboard') }}</h1><p>{{ t('Monitor stock, valuation and item movements.') }}</p></div>
      <a v-if="embedded" class="iv-button" href="/inventory-dashboard" target="_blank" rel="noopener">{{ t('Open inventory app') }}</a>
    </header>
    <form class="iv-filters iv-panel" @submit.prevent="load(0)">
      <label>{{ t('Register') }}<select v-model="profile" :disabled="busy || embedded" @change="changeProfile"><option v-for="p in profiles" :key="p" :value="p">{{ p }}</option></select></label>
      <label>{{ t('Warehouse') }}<select v-model="filters.warehouse" :disabled="busy"><option value="">{{ t('All accessible warehouses') }}</option><option v-for="w in warehouses" :key="w">{{ w }}</option></select></label>
      <label>{{ t('Search item') }}<input v-model="filters.search" maxlength="140" :disabled="busy" :placeholder="t('Item name or code')"></label>
      <label>{{ t('Valuation') }}<select v-model="filters.valuation" :disabled="busy"><option value="all">{{ t('All valuations') }}</option><option value="zero">{{ t('Zero valuation') }}</option><option value="positive">{{ t('Positive valuation') }}</option><option value="negative">{{ t('Negative valuation') }}</option></select></label>
      <label>{{ t('Stock') }}<select v-model="filters.stock" :disabled="busy"><option value="positive">{{ t('Positive stock') }}</option><option value="all">{{ t('All stock balances') }}</option></select></label>
      <button class="iv-button iv-primary" :disabled="busy || !profile">{{ t('Apply filters') }}</button>
    </form>
    <div class="iv-tools">
      <button class="iv-button" :disabled="busy || !profile" @click="emergency">{{ t('Emergency valuation setup') }}</button>
      <p>{{ t('Find positive stock with zero valuation; use last buying rate or estimate from selling price.') }}</p>
    </div>
    <section class="iv-panel iv-master-check">
      <div class="iv-heading"><div><h2>{{ t('Missing Item valuation rates') }}</h2><p>{{ t('Warehouse filters only inspect existing warehouse balances. This check reads Item records directly, including items with no warehouse record or no positive stock.') }}</p></div><button type="button" class="iv-button" :disabled="busy || masterBusy || !profile" @click="loadMissingItemRates(0)">{{ masterBusy ? t('Checking…') : t('Find missing Item valuation rates') }}</button></div>
      <p class="iv-caption">{{ t('Uses the selected register and item search. Warehouse, stock and warehouse-valuation filters do not apply to Item master defaults. Results are for items you can access; this does not validate historical shift posting.') }}</p>
      <p v-if="masterError" class="iv-notice iv-error" role="alert">{{ masterError }}</p>
      <template v-if="masterData">
        <div class="iv-table-wrap" tabindex="0" :aria-label="t('Items with missing default valuation')"><table><thead><tr><th>{{ t('Item') }}</th><th>{{ t('Stock unit') }}</th><th class="iv-number">{{ t('Item master valuation rate') }}</th><th>{{ t('Actions') }}</th></tr></thead><tbody>
          <tr v-for="item in masterData.items" :key="item.name"><th scope="row">{{ item.item_name }}<small>{{ item.name }}<template v-if="item.disabled"> · {{ t('Disabled') }}</template></small></th><td>{{ item.stock_uom }}</td><td class="iv-number">{{ number(item.valuation_rate) }}</td><td><a class="iv-button" :href="itemUrl(item.name)" target="_blank" rel="noopener">{{ t('Open Item in ERPNext') }}</a></td></tr>
          <tr v-if="!masterData.items.length"><td colspan="4" class="iv-empty">{{ t('No missing Item master valuations match this search. Historical stock or another posting rule may still block a shift; regenerate its repair report and retry closing.') }}</td></tr>
        </tbody></table></div>
        <div class="iv-pagination"><span>{{ t('Item master field only; not a warehouse valuation or a verified purchase cost.') }}</span><button type="button" class="iv-button" :disabled="masterBusy || !masterOffset" @click="loadMissingItemRates(masterOffset - 50)">{{ t('Previous') }}</button><button type="button" class="iv-button" :disabled="masterBusy || !masterData.has_more" @click="loadMissingItemRates(masterOffset + 50)">{{ t('Next') }}</button></div>
      </template>
    </section>
    <p v-if="busy" class="iv-notice" role="status">{{ busyLabel }}</p>
    <p v-if="error" class="iv-notice iv-error" role="alert">{{ error }}</p>
    <p v-if="success" class="iv-notice" role="status">{{ t('Valuation reconciliation submitted:') }} <a :href="documentUrl(success)" target="_blank" rel="noopener">{{ success }}</a></p>
    <p v-if="success && recoverySuccess" class="iv-notice" role="status">{{ t('Failed-shift recovery submitted. Wait for any ERPNext valuation repost to finish, then retry closing the affected shifts.') }}</p>
    <template v-if="data">
      <div class="iv-summary iv-panel">
        <div><span>{{ t('Warehouse rows on this page') }}</span><strong>{{ data.rows.length }}</strong></div>
        <div><span>{{ t('Stock value on this page') }} · {{ data.currency }}</span><strong>{{ money(pageValue) }}</strong></div>
        <div><span>{{ t('Zero-valuation rows on this page') }}</span><strong>{{ data.rows.filter(r => Number(r.valuation_rate) === 0).length }}</strong></div>
      </div>
      <p class="iv-caption">{{ data.company }} · {{ t('Valuations and selling prices in') }} {{ data.currency }}. {{ t('Posted warehouse stock; pending POS sales are not deducted.') }}</p>
      <div class="iv-panel iv-stock">
        <div class="iv-selection">
          <label><input type="checkbox" :checked="allSelected" :disabled="busy || !data.can_adjust || !eligible.length" @change="selectPage($event.target.checked)"> {{ t('Select this page') }}</label>
          <span>{{ selected.length }} {{ t('selected') }}</span>
          <button class="iv-button iv-primary" :disabled="busy || !data.can_adjust || !selected.length" @click="openAdjustment(false)">{{ t('Adjust selected') }}</button>
          <button class="iv-button" :disabled="busy || !data.can_adjust || !data.rows.length" @click="openAdjustment(true)">{{ t('Adjust all filtered') }}</button>
        </div>
        <div class="iv-table-wrap" tabindex="0" :aria-label="t('Inventory rows; scroll horizontally for more columns')">
          <table><thead><tr><th><span class="iv-sr">{{ t('Select') }}</span></th><th>{{ t('Item') }}</th><th>{{ t('Warehouse') }}</th><th class="iv-number">{{ t('Quantity') }}</th><th class="iv-number">{{ t('Valuation rate') }}</th><th class="iv-number">{{ t('Stock value') }}</th><th class="iv-number">{{ t('Selling price') }}</th><th>{{ t('Actions') }}</th></tr></thead>
            <tbody><tr v-for="r in data.rows" :key="key(r)">
              <td><input v-model="selected" type="checkbox" :value="key(r)" :disabled="busy || !data.can_adjust || !adjustable(r)" :aria-label="`${t('Select')} ${r.item_code}, ${r.warehouse}`"></td>
              <th scope="row"><strong>{{ r.item_name }}</strong><small>{{ r.item_code }}<template v-if="r.disabled"> · {{ t('Disabled') }}</template><template v-if="r.tracked"> · {{ t('Serial/batch') }}</template></small></th>
              <td>{{ r.warehouse }}</td><td class="iv-number">{{ number(r.actual_qty) }}<small>{{ r.stock_uom }}</small></td><td class="iv-number" :class="{ 'iv-zero': Number(r.valuation_rate) === 0 }">{{ number(r.valuation_rate) }}</td><td class="iv-number">{{ money(r.stock_value) }}</td><td class="iv-number">{{ r.selling_price == null ? '—' : number(r.selling_price) }}</td>
              <td><div class="iv-row-actions"><button class="iv-button" :disabled="busy || !data.can_move" @click="showMovements(r)">{{ t('Movement') }}</button><button class="iv-button" :disabled="busy || !data.can_adjust || !adjustable(r)" @click="selected = [key(r)]; openAdjustment(false)">{{ t('Adjust') }}</button></div></td>
            </tr><tr v-if="!data.rows.length"><td colspan="8" class="iv-empty">{{ t('No stock rows match these filters. Change the warehouse, search or valuation filter.') }}</td></tr></tbody>
          </table>
        </div>
        <div class="iv-pagination"><span>{{ t('Page') }} {{ Math.floor(offset / 50) + 1 }} · {{ t('Up to 50 warehouse rows per page') }}</span><button class="iv-button" :disabled="busy || !offset" @click="load(offset - 50)">{{ t('Previous') }}</button><button class="iv-button" :disabled="busy || !data.has_more" @click="load(offset + 50)">{{ t('Next') }}</button></div>
      </div>
      <p class="iv-caption">{{ t('Percentage estimates use the current generic selling price for the stock unit, before promotions, converted to company currency.') }} {{ t('Price list:') }} {{ data.price_list || '—' }}<template v-if="data.price_currency !== data.currency && data.exchange_rate"> · 1 {{ data.price_currency }} = {{ number(data.exchange_rate) }} {{ data.currency }}</template>. {{ t('Missing prices are skipped. These estimates are not recorded purchase costs.') }}</p>
      <p v-if="!data.can_adjust" class="iv-caption">{{ t('Valuation changes require a manager with stock adjustment and native reconciliation permissions. Sites with stock approval workflows must use ERPNext.') }}</p>
    </template>
    <section v-if="movementItem" ref="movementPanel" class="iv-panel iv-movements">
      <div class="iv-heading"><h2>{{ t('Movement') }} · {{ movementItem.item_name }}</h2><button class="iv-button" :disabled="busy" @click="movementItem = null">{{ t('Close') }}</button></div>
      <p>{{ movementItem.item_code }} · {{ movementItem.warehouse }}</p>
      <form class="iv-movement-filters" @submit.prevent="loadMovements(0)"><label>{{ t('From') }}<input v-model="movementDates.from_date" type="date" required :disabled="busy"></label><label>{{ t('To') }}<input v-model="movementDates.to_date" type="date" required :disabled="busy"></label><button class="iv-button" :disabled="busy">{{ t('Load movements') }}</button></form>
      <p class="iv-caption">{{ t('Posted stock ledger entries only. Unposted till sales appear after closing.') }}</p>
      <div class="iv-table-wrap" tabindex="0" :aria-label="t('Stock movement figures')"><table><thead><tr><th>{{ t('Date / time') }}</th><th>{{ t('Voucher') }}</th><th class="iv-number">{{ t('Quantity change') }}</th><th class="iv-number">{{ t('Balance') }}</th><th class="iv-number">{{ t('Valuation rate') }}</th><th class="iv-number">{{ t('Value change') }}</th><th class="iv-number">{{ t('Stock value') }}</th></tr></thead><tbody><tr v-for="r in movement.rows" :key="r.name"><td>{{ r.posting_date }}<small>{{ r.posting_time }}</small></td><td>{{ r.voucher_type }}<small>{{ r.voucher_no }}</small></td><td class="iv-number">{{ number(r.actual_qty) }}</td><td class="iv-number">{{ number(r.qty_after_transaction) }}</td><td class="iv-number">{{ number(r.valuation_rate) }}</td><td class="iv-number">{{ money(r.stock_value_difference) }}</td><td class="iv-number">{{ money(r.stock_value) }}</td></tr><tr v-if="!movement.rows.length"><td colspan="7" class="iv-empty">{{ t('No posted movements in this period.') }}</td></tr></tbody></table></div>
      <div class="iv-pagination"><button class="iv-button" :disabled="busy || !movementOffset" @click="loadMovements(movementOffset - 50)">{{ t('Previous') }}</button><button class="iv-button" :disabled="busy || !movement.has_more" @click="loadMovements(movementOffset + 50)">{{ t('Next') }}</button></div>
    </section>
    <dialog ref="drawer" class="iv-drawer" :aria-label="t('Valuation adjustment')" @cancel="cancelAdjustment" @close="review = null">
      <div class="iv-drawer-header"><h2>{{ t('Valuation adjustment') }}</h2><button class="iv-button" :disabled="busy" @click="drawer.close()">{{ t('Close') }}</button></div>
      <div class="iv-drawer-content">
        <p>{{ allFiltered ? t('All matching warehouse rows, up to 100. Narrow filters for larger selections.') : `${selected.length} ${t('selected warehouse rows')}` }}</p>
        <p class="iv-notice">{{ recoverClosing ? t('Failed-shift recovery preserves the ledger quantity before the affected sales. It backdates the valuation correction and can change historical accounts and profit.') : t('Quantity stays unchanged. Submitting changes inventory value and can post a gain or loss to the company stock adjustment account.') }}</p>
        <form @submit.prevent="previewAdjustments">
          <label class="iv-recovery-toggle"><input v-model="recoverClosing" type="checkbox" :disabled="busy">{{ t('Force recovery for failed shift closing') }}</label>
          <p v-if="recoverClosing" class="iv-caption">{{ t('Uses a date one second before the earliest affected unposted sale. Only rows belonging to failed shift postings are included. Review the historical date and quantities before submitting, then retry shift closing.') }}</p>
          <label>{{ t('Adjustment basis') }}<select v-model="basis" :disabled="busy"><option value="last_buying">{{ t('Last buying rate') }}</option><option value="selling_percentage">{{ t('Percentage of selling price') }}</option><option value="manual">{{ t('Manual valuation rate') }}</option></select></label>
          <p v-if="basis === 'last_buying'" class="iv-caption">{{ t('Uses the latest positive submitted Purchase Invoice or Purchase Receipt rate in this company, per stock unit. The exact rate is applied, without a percentage. Missing rates are skipped. Read access to both buying document types is required.') }}</p>
          <label v-else>{{ basis === 'manual' ? `${t('New valuation rate')} (${data?.currency || ''})` : t('Selling price percentage') }}<input v-model="amount" type="number" min="0.000001" :max="basis === 'selling_percentage' ? 100 : undefined" step="any" required :disabled="busy"></label>
          <label>{{ t('Reason') }}<textarea v-model="reason" maxlength="500" rows="3" required :disabled="busy"></textarea></label>
          <button class="iv-button iv-primary" :disabled="busy">{{ t('Preview adjustments') }}</button>
        </form>
        <p v-if="adjustError" class="iv-notice iv-error" role="alert">{{ adjustError }}</p>
        <p v-if="busy" role="status" class="iv-notice">{{ busyLabel }}</p>
        <template v-if="review">
          <h3>{{ t('Review adjustments') }} · {{ review.currency }}</h3>
          <div v-if="review.recovery" class="iv-notice" role="status">
            <strong>{{ t('Failed-shift recovery posting:') }} {{ review.recovery.posting_date }} {{ review.recovery.posting_time }}</strong>
            <p>{{ t('Affected shifts:') }} {{ review.recovery.shifts.join(', ') }}</p>
            <details><summary>{{ review.recovery.invoices.length }} {{ t('affected invoices') }}</summary><ul><li v-for="invoice in review.recovery.invoices" :key="invoice">{{ invoice }}</li></ul></details>
            <p>{{ t('Quantities below are historical ledger balances, not today’s stock counts.') }}</p>
          </div>
          <div class="iv-table-wrap" tabindex="0" :aria-label="t('Proposed valuation adjustments')"><table><thead><tr><th>{{ t('Item / warehouse') }}</th><th class="iv-number">{{ t('Quantity') }}</th><th class="iv-number">{{ t('Old rate') }}</th><th class="iv-number">{{ t('New rate') }}</th><th class="iv-number">{{ t('Value change') }}</th></tr></thead><tbody><tr v-for="r in review.rows" :key="key(r)"><th scope="row">{{ r.item_code }}<small>{{ r.warehouse }}</small></th><td class="iv-number">{{ number(r.qty) }}</td><td class="iv-number">{{ number(r.old_rate) }}</td><td class="iv-number">{{ number(r.new_rate) }}</td><td class="iv-number">{{ money(r.difference) }}</td></tr></tbody></table></div>
          <p class="iv-difference">{{ t('Estimated stock value change') }} <strong>{{ money(review.difference) }} {{ review.currency }}</strong></p>
          <details v-if="review.rows.some(r => r.buying_source)" open><summary>{{ t('Buying rate source documents') }}</summary><ul><li v-for="r in review.rows.filter(row => row.buying_source)" :key="key(r)">{{ r.item_code }} · {{ number(r.new_rate) }} {{ review.currency }} / {{ r.stock_uom }} · <a :href="purchaseUrl(r.buying_source)" target="_blank" rel="noopener">{{ r.buying_source.doctype }} {{ r.buying_source.name }}</a> · {{ r.buying_source.posting_date }}</li></ul></details>
          <p class="iv-caption">{{ t('Preview expires after 15 minutes. Changed stock, prices or access require a new preview.') }}</p>
          <details v-if="review.skipped.length" open><summary>{{ review.skipped.length }} {{ t('rows skipped') }}</summary><ul><li v-for="r in review.skipped" :key="key(r)">{{ r.item_code }} · {{ r.warehouse }}: {{ r.reason }}</li></ul></details>
          <button class="iv-button iv-primary iv-submit" :disabled="busy || !review.rows.length" @click="applyAdjustments">{{ review.recovery ? t('Submit failed-shift recovery') : t('Submit reconciliation') }}</button>
        </template>
      </div>
    </dialog>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { inventoryCall } from '../inventory/api'

const props = defineProps({ posProfile: { type: String, default: '' }, embedded: Boolean, translate: Function })
const t = text => props.translate ? props.translate(text) : text
const profiles = ref([]), profile = ref(props.posProfile), warehouses = ref([]), data = ref(null)
const filters = ref({ warehouse: '', search: '', valuation: 'all', stock: 'positive' })
const activeFilters = ref({ ...filters.value }), offset = ref(0), selected = ref([])
const busy = ref(false), busyLabel = ref(''), error = ref(''), success = ref('')
const recoverySuccess = ref(false)
const masterData = ref(null), masterBusy = ref(false), masterError = ref(''), masterOffset = ref(0)
const drawer = ref(null), allFiltered = ref(false), basis = ref('last_buying'), amount = ref(70), reason = ref('')
const recoverClosing = ref(false)
const review = ref(null), adjustError = ref(''), movementItem = ref(null), movement = ref({ rows: [], has_more: false }), movementOffset = ref(0)
const movementPanel = ref(null)
const movementDates = ref({ from_date: '', to_date: '' }), today = ref('')
const number = value => Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 6 })
const money = value => Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const key = row => JSON.stringify([row.item_code, row.warehouse])
const adjustable = row => !row.disabled && !row.tracked && Number(row.actual_qty) > 0
const eligible = computed(() => (data.value?.rows || []).filter(adjustable))
const allSelected = computed(() => eligible.value.length > 0 && eligible.value.every(r => selected.value.includes(key(r))))
const pageValue = computed(() => (data.value?.rows || []).reduce((sum, r) => sum + Number(r.stock_value || 0), 0))
const documentUrl = name => '/app/stock-reconciliation/' + encodeURIComponent(name)
const itemUrl = name => '/app/item/' + encodeURIComponent(name)
async function loadMissingItemRates(start = 0) {
  if (masterBusy.value || !profile.value) return
  const requestedProfile = profile.value, search = filters.value.search
  masterBusy.value = true; masterError.value = ''; masterData.value = null
  try {
    const result = await inventoryCall('missing_item_valuations', { pos_profile: requestedProfile, search, start })
    if (profile.value === requestedProfile && filters.value.search === search) { masterData.value = result; masterOffset.value = start }
  } catch (e) { if (profile.value === requestedProfile && filters.value.search === search) masterError.value = e.message }
  finally { masterBusy.value = false }
}
watch(() => [profile.value, filters.value.search], () => { masterData.value = null; masterError.value = ''; masterOffset.value = 0 })
const purchaseUrl = source => '/app/' + source.doctype.toLowerCase().replaceAll(' ', '-') + '/' + encodeURIComponent(source.name)
function clearResults() { data.value = null; selected.value = []; review.value = null; movementItem.value = null; success.value = '' }
function changeProfile() { filters.value.warehouse = ''; warehouses.value = []; clearResults() }
watch(filters, clearResults, { deep: true })
watch([basis, amount, reason, recoverClosing], () => { review.value = null; adjustError.value = '' })
watch(() => props.posProfile, value => { if (value && value !== profile.value) { profile.value = value; filters.value.warehouse = ''; clearResults(); load(0) } })
function selectPage(checked) { selected.value = checked ? eligible.value.map(key) : [] }
async function load(start = 0) {
  if (busy.value || !profile.value) return
  busy.value = true; busyLabel.value = t('Loading inventory…'); error.value = ''; clearResults()
  try {
    data.value = await inventoryCall('inventory', { pos_profile: profile.value, ...filters.value, start })
    warehouses.value = data.value.warehouses; offset.value = start; activeFilters.value = { ...filters.value }
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
async function emergency() {
  filters.value = { ...filters.value, valuation: 'zero', stock: 'positive' }
  basis.value = 'last_buying'; amount.value = 70
  await nextTick(); await load(0)
  if (data.value?.can_adjust && data.value.rows.length) await openAdjustment(true)
}
async function openAdjustment(all) {
  allFiltered.value = all; review.value = null; adjustError.value = ''; reason.value = ''
  await nextTick(); drawer.value.showModal()
}
function cancelAdjustment(event) { if (busy.value) event.preventDefault() }
async function previewAdjustments() {
  if (busy.value) return
  busy.value = true; busyLabel.value = t('Checking stock and calculating adjustments…'); adjustError.value = ''; review.value = null
  try {
    review.value = await inventoryCall('preview', {
      pos_profile: profile.value, basis: basis.value, amount: amount.value, reason: reason.value,
      recover_closing: recoverClosing.value ? 1 : 0,
      ...(allFiltered.value ? { filters: activeFilters.value } : { rows: data.value.rows.filter(r => selected.value.includes(key(r))) }),
    }, true)
  } catch (e) { adjustError.value = e.message } finally { busy.value = false }
}
async function applyAdjustments() {
  if (busy.value || !review.value?.rows.length) return
  busy.value = true; busyLabel.value = t('Submitting valuation reconciliation…'); adjustError.value = ''
  let result
  const wasRecovery = Boolean(review.value.recovery)
  try {
    // Retain this preview ID on errors/timeouts. Retrying cannot create a second reconciliation.
    result = await inventoryCall('apply', { preview_id: review.value.preview_id }, true)
    drawer.value.close()
  } catch (e) { adjustError.value = e.message } finally { busy.value = false }
  if (result) { await load(0); success.value = result.name; recoverySuccess.value = wasRecovery }
}
async function showMovements(row) {
  movementItem.value = row; movement.value = { rows: [], has_more: false }
  const begin = new Date(today.value + 'T00:00:00Z'); begin.setUTCDate(begin.getUTCDate() - 29)
  movementDates.value = { from_date: begin.toISOString().slice(0, 10), to_date: today.value }
  await loadMovements(0)
  await nextTick(); movementPanel.value?.scrollIntoView({ block: 'start' })
}
async function loadMovements(start) {
  if (busy.value || !movementItem.value) return
  busy.value = true; busyLabel.value = t('Loading item movements…'); error.value = ''; movement.value = { rows: [], has_more: false }
  try {
    movement.value = await inventoryCall('movements', { pos_profile: profile.value, item_code: movementItem.value.item_code, warehouse: movementItem.value.warehouse, ...movementDates.value, start })
    movementOffset.value = start
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
onMounted(async () => {
  busy.value = true; busyLabel.value = t('Checking inventory access…')
  try {
    const config = await inventoryCall('bootstrap'); profiles.value = config.profiles; today.value = config.today
    profile.value = props.posProfile || config.profiles[0] || ''
    if (!profile.value) error.value = t('No accessible registers. Ask a manager to assign a POS Profile.')
  } catch (e) { error.value = e.message } finally { busy.value = false }
  if (profile.value && !error.value) await load(0)
})
</script>

<style scoped>
.inventory-workspace { --iv-ink: var(--text, #25334a); --iv-muted: var(--text-muted, #68778d); --iv-border: var(--border, #dfe8eb); --iv-surface: var(--card-bg, #fff); --iv-brand: var(--brand-dark, #087e79); color: var(--iv-ink); padding: 24px; width: 100%; min-width: 0; overflow: auto; font-size: 14px; box-sizing: border-box; }
.inventory-workspace * { box-sizing: border-box; }
.iv-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 20px; }
h1 { font-size: 26px; line-height: 1.2; letter-spacing: -.7px; margin: 0 0 6px; } h2 { font-size: 19px; margin: 0; } h3 { font-size: 16px; margin: 24px 0 12px; }
p { margin: 0; line-height: 1.6; } .iv-heading p, .iv-caption { color: var(--iv-muted); }
.iv-panel { background: var(--iv-surface); border: 1px solid var(--iv-border); border-radius: 10px; margin-bottom: 16px; }
.iv-master-check { padding: 16px; }
.iv-filters { padding: 16px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: end; gap: 14px; }
label { display: flex; flex-direction: column; gap: 7px; font-size: 12px; font-weight: 600; }
input:not([type=checkbox]), select, textarea { font: inherit; font-size: 14px; width: 100%; min-height: 42px; padding: 9px 11px; background: var(--iv-surface); color: var(--iv-ink); border: 1px solid var(--iv-border); border-radius: 6px; }
input[type=checkbox] { width: 17px; height: 17px; accent-color: var(--iv-brand); flex-shrink: 0; }
.iv-button { display: inline-flex; justify-content: center; align-items: center; gap: 6px; min-height: 40px; padding: 9px 13px; border: 1px solid var(--iv-border); border-radius: 6px; background: var(--iv-surface); color: var(--iv-ink); cursor: pointer; font: inherit; font-size: 13px; font-weight: 600; text-decoration: none; transition: background 140ms, border-color 140ms; }
.iv-button:hover:not(:disabled) { background: var(--surface-2, #f2f5f8); border-color: var(--iv-muted); } .iv-button:active:not(:disabled) { transform: translateY(1px); }
.iv-primary { background: var(--iv-brand); color: var(--iv-primary-ink, #fff); border-color: var(--iv-brand); } .iv-primary:hover:not(:disabled) { background: var(--brand-dark, #087e79); border-color: var(--iv-brand); filter: brightness(.94); }
:global([data-theme='dark']) .inventory-workspace { --iv-primary-ink: #091426; }
button:disabled, select:disabled, input:disabled, textarea:disabled { opacity: .5; cursor: not-allowed; }
:focus-visible { outline: 3px solid var(--brand, #13a795); outline-offset: 3px; }
.iv-tools { display: flex; align-items: center; gap: 12px; margin: 0 0 18px; } .iv-tools p { font-size: 12px; color: var(--iv-muted); }
.iv-summary { display: grid; grid-template-columns: repeat(3, 1fr); padding: 18px; gap: 20px; } .iv-summary div + div { border-left: 1px solid var(--iv-border); padding-left: 20px; } .iv-summary span { display: block; font-size: 12px; color: var(--iv-muted); } .iv-summary strong { display: block; margin-top: 5px; font-size: 26px; letter-spacing: -.6px; overflow-wrap: anywhere; }
.iv-caption { font-size: 12px; margin: 10px 0 16px; } .iv-selection { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 14px; } .iv-selection label { flex-direction: row; align-items: center; } .iv-selection span { color: var(--iv-muted); font-size: 12px; margin-right: auto; }
.iv-table-wrap { overflow: auto; width: 100%; } table { width: 100%; border-collapse: collapse; font-size: 12px; } th, td { text-align: left; padding: 13px 12px; border-bottom: 1px solid var(--iv-border); vertical-align: middle; } thead { background: var(--surface-2, #f2f5f8); } thead th { white-space: nowrap; font-weight: 600; } tbody th { min-width: 160px; font-weight: 500; } small { display: block; color: var(--iv-muted); font-size: 11px; margin-top: 4px; } .iv-number { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; } .iv-zero { color: var(--amber, #8a6100); font-weight: 700; } .iv-row-actions { display: flex; gap: 6px; } .iv-row-actions button { min-height: 34px; padding: 6px 10px; }
.iv-empty { text-align: center; color: var(--iv-muted); padding: 32px 16px; } .iv-pagination { display: flex; justify-content: flex-end; align-items: center; padding: 12px; gap: 10px; } .iv-pagination span { margin-right: auto; font-size: 12px; color: var(--iv-muted); }
.iv-notice { padding: 14px; background: var(--surface-2, #f2f5f8); border: 1px solid var(--iv-border); border-radius: 6px; margin: 12px 0; font-size: 13px; } .iv-error { border-left: 3px solid var(--red, #e0413f); } a { color: var(--iv-brand); }
.iv-movements { padding: 18px; } .iv-movement-filters { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 12px; margin-top: 16px; }
.iv-drawer { position: fixed; inset: 0 0 0 auto; margin: 0 0 0 auto; padding: 0; width: min(700px, 100%); height: 100dvh; max-height: 100dvh; max-width: 100%; border: 0; border-left: 1px solid var(--iv-border); background: var(--iv-surface); color: var(--iv-ink); font: inherit; box-shadow: -12px 0 40px #10254b22; } .iv-drawer::backdrop { background: #10254b66; } .iv-drawer-header { background: var(--topbar-bg, #10254b); color: #fff; padding: 18px 20px; display: flex; justify-content: space-between; align-items: center; gap: 12px; position: sticky; top: 0; z-index: 1; } .iv-drawer-header button { min-height: 36px; } .iv-drawer-content { padding: 20px 20px calc(24px + env(safe-area-inset-bottom)); } .iv-drawer form { display: grid; gap: 16px; margin-top: 20px; } .iv-difference { display: flex; justify-content: space-between; gap: 12px; margin: 16px 0; padding: 14px; background: var(--surface-2, #f2f5f8); border-radius: 6px; } .iv-submit { width: 100%; margin-top: 20px; } details { font-size: 12px; line-height: 1.7; } summary { cursor: pointer; } li { margin-bottom: 6px; } .iv-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.iv-recovery-toggle { flex-direction: row; align-items: center; font-size: 14px; line-height: 1.5; }
@media (max-width: 800px) { .inventory-workspace { padding: 16px; } .iv-heading { align-items: flex-start; flex-direction: column; } .iv-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); } .iv-summary { gap: 12px; } .iv-summary strong { font-size: 21px; } }
@media (max-width: 500px) { h1 { font-size: 24px; } .iv-filters { grid-template-columns: 1fr; } .iv-summary { grid-template-columns: 1fr; gap: 12px; } .iv-summary div + div { border-left: 0; padding: 12px 0 0; border-top: 1px solid var(--iv-border); } .iv-tools { align-items: stretch; flex-direction: column; } .iv-selection .iv-button { flex: 1; } .iv-pagination { flex-wrap: wrap; } .iv-pagination span { width: 100%; } .iv-drawer-content { padding: 16px; } .iv-difference { flex-direction: column; } }
@media (prefers-reduced-motion: reduce) { .iv-button { transition: none; } .iv-button:active:not(:disabled) { transform: none; } }
</style>
