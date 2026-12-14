<template>
  <section class="warranties" :aria-label="t('Warranties')">
    <header class="warranty-heading"><div><h1>{{ t('Warranties') }}</h1><p class="muted">{{ t('Find a sold unit, receive a claim, and follow its repair or replacement.') }}</p></div><button class="btn btn-outline" :disabled="busy || loading || offline || pending" @click="refresh">{{ t('Refresh') }}</button></header>
    <p v-if="offline" class="warranty-notice" role="status">{{ t('Warranties need a connection. Current entries remain here for retry.') }}</p>
    <p v-if="error" class="warranty-error" role="alert">{{ error }}</p>
    <p v-if="loading" role="status">{{ t('Loading…') }}</p>
    <template v-if="options">
      <div class="warranty-layout">
        <section class="card warranty-card">
          <h2>{{ t('Find warranty') }}</h2>
          <form class="warranty-search" @submit.prevent="lookup"><label>{{ t('Serial or invoice number') }}<input v-model.trim="query" maxlength="140" required :disabled="busy || offline || pending" /></label><button class="btn btn-primary" :disabled="busy || offline || pending">{{ t('Find') }}</button></form>
          <p v-if="searched && !entitlements.length" class="muted">{{ t('No serialized sale found. Enter the exact serial or invoice number and check the selected customer and outlet access.') }}</p>
          <p v-if="truncated" class="warranty-notice">{{ t('Only the first matching units are shown. Search by an exact serial number.') }}</p>
          <article v-for="unit in entitlements" :key="unit.source_type + unit.source_row + unit.serial_no" class="warranty-unit">
            <header><strong>{{ unit.item_name }}</strong><span class="warranty-badge" :class="{ covered: unit.covered }">{{ t(unit.returned ? 'Returned' : unit.covered ? 'Under Warranty' : 'Out of Warranty') }}</span></header>
            <p><b>{{ unit.serial_no }}</b> · {{ unit.customer_name }}</p>
            <p class="muted">{{ unit.source_name }} · {{ unit.start_date }} → {{ unit.end_date || t('No warranty') }}</p>
            <p v-if="unit.historical_estimate" class="warranty-notice">{{ t('Historical estimate: verify the original invoice terms before approving coverage.') }}</p>
            <p v-if="unit.terms" class="warranty-text">{{ unit.terms }}</p>
            <p v-if="unit.supplier || unit.supplier_end" class="muted">{{ t('Supplier warranty') }}: {{ unit.supplier || t('Supplier not recorded') }} · {{ unit.supplier_end || t('No warranty') }} · {{ t(unit.supplier_covered ? 'Under Warranty' : 'Out of Warranty') }}</p>
            <button v-if="options.can_create && !unit.returned" class="btn btn-outline" :disabled="busy || offline || pending" @click="startClaim(unit)">{{ t('Receive claim') }}</button>
          </article>
          <form v-if="intake" class="warranty-intake" @submit.prevent="createClaim">
            <h3>{{ t('Receive claim') }} · {{ intake.serial_no }}</h3>
            <p>{{ t(intake.covered ? 'Coverage is available. Record the fault for assessment.' : 'This is outside the recorded coverage. Intake records the fault and does not authorize a free repair.') }}</p>
            <label>{{ t('Fault / customer complaint') }}<textarea v-model.trim="complaint" rows="4" maxlength="5000" required :disabled="busy || pending" /></label>
            <div class="warranty-actions"><button class="btn btn-primary" :disabled="busy || offline">{{ t(pending ? 'Check and retry saved request' : 'Create claim') }}</button><button type="button" class="btn btn-outline" :disabled="busy || pending" @click="intake = null">{{ t('Cancel') }}</button></div>
          </form>
        </section>
        <section class="card warranty-card">
          <div class="warranty-heading"><h2>{{ t('Claims') }}</h2><select v-model="stageFilter" :aria-label="t('Claim stage')" :disabled="busy || pending" @change="page = 0; loadClaims()"><option value="">{{ t('All stages') }}</option><option v-for="stage in options.stages" :key="stage" :value="stage">{{ t(stage) }}</option></select></div>
          <button v-for="row in claims" :key="row.name" class="warranty-claim" :disabled="busy || offline || pending" @click="openClaim(row.name)"><span><strong>{{ row.name }}</strong><small>{{ row.item_name || row.item_code }} · {{ row.serial_no }}</small></span><span>{{ t(row.esafepos_service_stage || row.status) }}</span></button>
          <p v-if="!claims.length" class="muted">{{ t('No matching claims at this outlet.') }}</p>
          <div class="warranty-actions"><button v-if="page" class="btn btn-outline" :disabled="busy || pending" @click="page--; loadClaims()">{{ t('Previous') }}</button><button v-if="hasMore" class="btn btn-outline" :disabled="busy || pending" @click="page++; loadClaims()">{{ t('Next') }}</button></div>
        </section>
      </div>
      <section v-if="selected" class="card warranty-card warranty-detail">
        <header class="warranty-heading"><div><h2>{{ selected.name }} · {{ selected.serial_no }}</h2><p class="muted">{{ selected.customer }} · {{ selected.item_name || selected.item_code }}</p></div><span class="warranty-badge">{{ t(selected.esafepos_service_stage) }}</span></header>
        <div class="warranty-facts"><p><b>{{ t('Customer warranty') }}</b><span>{{ selected.esafepos_warranty_start }} → {{ selected.warranty_expiry_date || t('No warranty') }}</span></p><p v-if="selected.esafepos_supplier || selected.esafepos_supplier_end"><b>{{ t('Supplier warranty') }}</b><span>{{ selected.esafepos_supplier || t('Supplier not recorded') }} · {{ selected.esafepos_supplier_start }} → {{ selected.esafepos_supplier_end || t('No warranty') }}</span></p><p><b>{{ t('Replacement warranty') }}</b><span>{{ t('A new warranty starts from the replacement sale date.') }}</span></p></div>
        <p v-if="selected.esafepos_warranty_estimated" class="warranty-notice">{{ t('Historical estimate: verify the original invoice terms before approving coverage.') }}</p>
        <p class="warranty-text"><b>{{ t('Complaint') }}</b><br />{{ selected.complaint }}</p>
        <div class="warranty-actions"><a class="btn btn-outline" :href="'/app/warranty-claim/' + encodeURIComponent(selected.name)" target="_blank" rel="noopener">{{ t('Open claim in ERPNext') }}</a><router-link class="btn btn-outline" :to="sourceRoute(selected.esafepos_source_type, selected.esafepos_source_name, selected.customer)">{{ t('Open original sale') }}</router-link><router-link v-if="selected.esafepos_source_type === 'Sales Invoice'" class="btn btn-outline" :to="{path:'/b2b',query:{tab:'invoices',customer:selected.customer}}">{{ t('Returns and replacement sales') }}</router-link><router-link v-if="session.permissions.edit_items" class="btn btn-outline" :to="{path:'/items',query:{item:selected.item_code,section:'details'}}">{{ t('Item warranty settings') }}</router-link></div>
        <form v-if="options.can_update && !closed" class="warranty-resolution" @submit.prevent="saveClaim">
          <fieldset :disabled="busy || offline || pending">
            <div class="warranty-pair"><label>{{ t('Service stage') }}<select v-model="edit.stage" :aria-label="t('Service stage')"><option v-for="stage in options.stages" :key="stage" :value="stage">{{ t(stage) }}</option></select></label><label v-if="selected.esafepos_supplier">{{ t('Supplier claim reference') }}<input v-model.trim="edit.supplier_reference" maxlength="140" /></label></div>
            <label v-if="edit.stage === 'Closed'">{{ t('Outcome') }}<select v-model="edit.outcome" :aria-label="t('Outcome')" required><option value="">{{ t('Choose outcome') }}</option><option v-for="outcome in options.outcomes" :key="outcome" :value="outcome">{{ t(outcome) }}</option></select></label>
            <template v-if="edit.stage === 'Closed' && ['Replaced','Refunded'].includes(edit.outcome)">
              <p class="muted">{{ t('Create and submit the stock/accounting documents through the sale screens first, then link them here. Saving this claim does not post a refund or move goods.') }}</p>
              <div class="warranty-pair"><label>{{ t('Return type') }}<select v-model="edit.return_type" :aria-label="t('Return type')" required><option>POS Invoice</option><option>Sales Invoice</option></select></label><label>{{ t('Submitted return number') }}<input v-model.trim="edit.return_name" required maxlength="140" /></label></div>
              <template v-if="edit.outcome === 'Replaced'"><div class="warranty-pair"><label>{{ t('Replacement sale type') }}<select v-model="edit.replacement_type" :aria-label="t('Replacement sale type')" required><option>POS Invoice</option><option>Sales Invoice</option></select></label><label>{{ t('Submitted replacement sale') }}<input v-model.trim="edit.replacement_name" required maxlength="140" /></label></div><label>{{ t('Replacement serial number') }}<input v-model.trim="edit.replacement_serial" required maxlength="140" /></label></template>
            </template>
            <label>{{ t('Assessment / resolution notes') }}<textarea v-model.trim="edit.resolution_details" rows="4" maxlength="5000" :required="['Closed','Cancelled'].includes(edit.stage)" /></label>
          </fieldset>
          <button class="btn btn-primary" :disabled="busy || offline">{{ t(pending ? 'Check and retry saved request' : 'Save claim progress') }}</button>
        </form>
        <template v-if="closed"><p class="warranty-text"><b>{{ t(selected.esafepos_outcome || selected.status) }}</b><br />{{ selected.resolution_details }}</p><p v-if="selected.esafepos_return_name">{{ t('Return') }}: {{ selected.esafepos_return_name }}</p><p v-if="selected.esafepos_replacement_name">{{ t('Replacement') }}: {{ selected.esafepos_replacement_name }} · {{ selected.esafepos_replacement_serial }}</p></template>
        <details v-if="selected.history?.length"><summary>{{ t('Claim history') }}</summary><ol class="warranty-history"><li v-for="(entry,index) in selected.history" :key="index"><small class="muted">{{ entry.creation }} · {{ entry.comment_by }}</small><p class="warranty-text">{{ entry.content }}</p></li></ol></details>
      </section>
    </template>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { call, OfflineError } from '../api'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const props = defineProps({ profile: String, customer: String, initialQuery: String, disabled: Boolean })
const emit = defineEmits(['dirty', 'busy'])
const session = useSessionStore()
const currentProfile = computed(() => props.profile || session.posProfile)
const offline = computed(() => session.offline || props.disabled || currentProfile.value !== session.posProfile)
const options = ref(null), query = ref(props.initialQuery || ''), entitlements = ref([]), searched = ref(false), truncated = ref(false)
const claims = ref([]), page = ref(0), hasMore = ref(false), stageFilter = ref(''), selected = ref(null), edit = ref({})
const intake = ref(null), complaint = ref(''), loading = ref(false), busy = ref(false), error = ref(''), pending = ref(false)
const closed = computed(() => ['Closed','Cancelled'].includes(selected.value?.status))
let generation = 0, attempt = null, lookupRequest = 0, claimRequest = 0, listRequest = 0
const savedEdit = ref('')
const dirty = computed(() => Boolean(pending.value || intake.value || (selected.value && !closed.value && JSON.stringify(edit.value) !== savedEdit.value)))
watch(dirty, value => emit('dirty', value))
watch(busy, value => emit('busy', value))
const api = (method, args = {}) => call('esafepos.api.warranties.' + method, { pos_profile: currentProfile.value, ...args })
const sourceRoute = (kind, name, customer) => kind === 'POS Invoice' ? {path:'/history',query:{invoice:name}} : {path:'/b2b',query:{tab:'invoices',doctype:kind,name,customer}}
function safeToChange() { return !busy.value && !pending.value && (!dirty.value || window.confirm(t('Discard unsaved warranty entries?'))) }
async function refresh() {
  if (!safeToChange()) return
  selected.value = null; intake.value = null
  const token = ++generation
  error.value = ''; loading.value = true
  try {
    const result = await api('get_context')
    if (token !== generation) return
    options.value = result
    await loadClaims()
  } catch (e) { if (token === generation) error.value = e.message }
  finally { if (token === generation) loading.value = false }
}
async function lookup() {
  if (offline.value || !safeToChange()) return
  claimRequest++
  const token = generation, request = ++lookupRequest
  error.value = ''; loading.value = true; intake.value = null; selected.value = null; attempt = null
  try {
    const result = await api('lookup', { query: query.value, customer: props.customer || null })
    if (token !== generation || request !== lookupRequest) return
    entitlements.value = result.items; searched.value = true; truncated.value = result.truncated
  } catch (e) { if (token === generation && request === lookupRequest) error.value = e.message }
  finally { if (token === generation && request === lookupRequest) loading.value = false }
}
async function loadClaims() {
  if (offline.value) return
  const token = generation, request = ++listRequest
  try {
    const result = await api('list_claims', { customer: props.customer || null, status: stageFilter.value, start: page.value * 20 })
    if (token === generation && request === listRequest) { claims.value = result.items; hasMore.value = result.has_more }
  } catch (e) { if (token === generation && request === listRequest) error.value = e.message }
}
function startClaim(unit) { if (!safeToChange()) return; claimRequest++; lookupRequest++; loading.value = false; intake.value = unit; complaint.value = ''; selected.value = null; attempt = null }
function chooseClaim(result) {
  selected.value = result; intake.value = null
  edit.value = { stage: result.esafepos_service_stage || 'Received', outcome: result.esafepos_outcome || '', resolution_details: result.resolution_details || '', supplier_reference: result.esafepos_supplier_reference || '', return_type: result.esafepos_source_type, return_name: result.esafepos_return_name || '', replacement_type: result.esafepos_source_type, replacement_name: result.esafepos_replacement_name || '', replacement_serial: result.esafepos_replacement_serial || '' }
  savedEdit.value = JSON.stringify(edit.value)
}
async function openClaim(name) {
  if (!safeToChange()) return
  lookupRequest++; loading.value = false
  const token = generation, request = ++claimRequest
  try { const result = await api('get_claim', {name}); if (token === generation && request === claimRequest) chooseClaim(result) }
  catch (e) { if (token === generation && request === claimRequest) error.value = e.message }
}
async function mutate(method, args) {
  if (busy.value || offline.value) return
  lookupRequest++; claimRequest++; loading.value = false
  const token = generation
  if (!attempt) attempt = { method, args: JSON.parse(JSON.stringify({...args, request_id: globalThis.crypto.randomUUID()})) }
  busy.value = true; error.value = ''
  try {
    const result = await api(attempt.method, attempt.args)
    if (token !== generation) return
    attempt = null; pending.value = false; chooseClaim(result); await loadClaims()
  } catch (e) {
    if (token === generation) { pending.value = pending.value || e instanceof OfflineError; if (!pending.value) attempt = null; error.value = e.message }
  } finally { if (token === generation) busy.value = false }
}
function createClaim() { if (!intake.value) return; return mutate('create_claim', { source_type:intake.value.source_type, source_name:intake.value.source_name, source_row:intake.value.source_row, serial_no:intake.value.serial_no, complaint:complaint.value }) }
function saveClaim() { return mutate('update_claim', { name:selected.value.name, expected_modified:selected.value.modified, values:edit.value }) }
watch(() => [currentProfile.value, props.customer], () => {
  generation++; options.value = null; selected.value = null; intake.value = null; entitlements.value = []; claims.value = []; searched.value = false; page.value = 0; attempt = null; pending.value = false; busy.value = false; savedEdit.value = ''
  if (!offline.value) refresh()
}, { immediate:true })
watch(() => props.initialQuery, value => { if (!dirty.value) query.value = value || '' })
watch(offline, value => { if (!value && !options.value && !dirty.value) refresh() })
onBeforeUnmount(() => { generation++; emit('dirty', false); emit('busy', false) })
</script>

<style scoped>
.warranties { display:grid; gap:20px; padding:20px; min-width:0; }
.warranty-heading, .warranty-actions, .warranty-unit header { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; }
h1, h2, h3, p { margin:0; } h1 { font-size:24px; } h2 { font-size:18px; } h3 { font-size:16px; }
.warranty-heading p { margin-top:6px; }
.warranty-layout { display:grid; grid-template-columns:minmax(0, 1fr) minmax(280px, .75fr); gap:20px; align-items:start; }
.warranty-card { display:grid; gap:16px; padding:20px; min-width:0; }
.warranty-search { display:flex; align-items:end; gap:10px; } .warranty-search label { flex:1; }
label { display:grid; gap:6px; min-width:0; } input, select, textarea { width:100%; min-width:0; }
.warranty-heading select { width:auto; max-width:100%; }
.warranty-unit { display:grid; gap:10px; padding:16px 0; border-top:1px solid var(--border); }
.warranty-badge { border:1px solid var(--border); border-radius:6px; padding:4px 8px; font-size:12px; }
.warranty-badge.covered { color:var(--brand-dark); background:var(--surface-2); }
.warranty-claim { display:flex; text-align:start; justify-content:space-between; gap:12px; padding:14px 0; border:0; border-bottom:1px solid var(--border); background:transparent; color:inherit; }
.warranty-claim span:first-child { display:grid; gap:6px; } .warranty-claim small { color:var(--text-muted); }
.warranty-intake, .warranty-resolution, fieldset { display:grid; gap:14px; }
fieldset { padding:0; margin:0; border:0; min-width:0; }
.warranty-actions { justify-content:flex-start; } .warranty-text { white-space:pre-wrap; overflow-wrap:anywhere; }
.warranty-notice { padding:12px; background:var(--surface-2); border-radius:6px; }
.warranty-error { color:var(--red); } .warranty-pair, .warranty-facts { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }
.warranty-facts p { display:grid; gap:6px; } .warranty-history { padding-inline-start:20px; } .warranty-history li { padding:10px 0; }
@media(max-width:850px) { .warranty-layout { grid-template-columns:minmax(0,1fr); } }
@media(max-width:700px) { .warranties { padding:12px; } .warranty-card { padding:16px; } .warranty-pair,.warranty-facts { grid-template-columns:minmax(0,1fr); } .warranty-search { flex-wrap:wrap; } .warranty-search label { flex-basis:100%; } }
</style>
