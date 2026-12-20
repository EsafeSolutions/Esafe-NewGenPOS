<template>
  <section class="buying-documents" :aria-label="t('Buying documents')">
    <div class="buying-doc-toolbar">
      <div><h2>{{ t(kind) }}</h2><p class="muted">{{ t('All suppliers in this company. Open a document to follow its connected buying flow.') }}</p></div>
      <button v-if="currentKind?.create" class="btn btn-primary" :disabled="locked || session.offline" @click="createDocument">{{ t('New {type}', { type: kind.toLowerCase() }) }}</button>
    </div>
    <nav class="buying-doc-kinds" :aria-label="t('Buying options')"><button v-for="entry in catalogue.kinds" :key="entry.name" class="btn" :class="entry.name === kind ? 'btn-primary' : 'btn-outline'" :disabled="locked" :aria-pressed="entry.name === kind" @click="changeKind(entry.name)">{{ t(entry.name) }}</button></nav>
    <p v-if="session.offline" class="buying-doc-error" role="alert">{{ t('Connect to the server to view or change buying documents.') }}</p>
    <p v-if="error" class="buying-doc-error" role="alert">{{ error }}</p>
    <p v-if="success" class="buying-doc-success" role="status">{{ success }}</p>
    <div v-if="uncertain" class="buying-doc-error" role="alert">{{ t('The server response was lost. Check the posting result before changing this document.') }} <button class="btn btn-outline" :disabled="busy || session.offline" @click="retry">{{ t('Check document result') }}</button></div>
    <form class="card buying-doc-filters" @submit.prevent="loadList(true)">
      <label>{{ t('Find document') }}<input v-model="filters.search" :disabled="locked" :placeholder="t('Document, supplier or invoice reference')" /></label>
      <label>{{ t('Status') }}<select v-model="filters.status" :disabled="locked"><option value="">{{ t('All statuses') }}</option><option v-for="status in statusOptions" :key="status" :value="status">{{ t(status) }}</option></select></label>
      <label>{{ t('From date') }}<input v-model="filters.from_date" type="date" :disabled="locked" /></label>
      <label>{{ t('To date') }}<input v-model="filters.to_date" type="date" :min="filters.from_date" :disabled="locked" /></label>
      <button class="btn btn-outline" :disabled="locked || session.offline">{{ t('Search documents') }}</button>
    </form>
    <div class="card buying-doc-list" :aria-busy="listLoading">
      <p v-if="listLoading" class="muted">{{ t('Loading documents…') }}</p>
      <div class="buying-doc-table-wrap"><table><thead><tr><th>{{ t('Document') }}</th><th>{{ t('Supplier') }}</th><th>{{ t('Date') }}</th><th>{{ t('Status') }}</th><th class="numeric">{{ t('Total') }}</th><th class="numeric">{{ t(kind === 'Purchase Order' ? 'Received / billed' : 'Outstanding') }}</th></tr></thead><tbody>
        <tr v-for="row in listing.rows" :key="row.name"><td><button class="invoice-link" :disabled="locked" @click="openDocument(row.doctype, row.name)">{{ row.name }}</button><small v-if="row.is_return">{{ t('Supplier return') }}</small></td><td>{{ row.supplier || '—' }}</td><td>{{ String(row.date || '').slice(0, 10) }}</td><td><span class="buying-doc-status" :class="{ cancelled: row.docstatus === 2 }">{{ t(row.status) }}</span></td><td class="numeric">{{ row.total == null ? '—' : money(row.total, row.currency || listing.currency) }}</td><td class="numeric"><template v-if="kind === 'Purchase Order'">{{ row.received ?? 0 }}% / {{ row.billed ?? 0 }}%</template><template v-else>{{ row.outstanding == null ? '—' : money(row.outstanding, row.currency || listing.currency) }}</template></td></tr>
      </tbody></table></div>
      <p v-if="!listLoading && !listing.rows.length" class="buying-doc-empty">{{ t('No documents match these filters.') }}</p>
      <div class="buying-doc-pagination"><button class="btn btn-outline" :disabled="locked || listLoading || !start" @click="page(-50)">{{ t('Previous') }}</button><span>{{ t('{count} documents shown', { count: listing.rows.length }) }}</span><button class="btn btn-outline" :disabled="locked || listLoading || !listing.has_more" @click="page(50)">{{ t('Next') }}</button></div>
    </div>

    <section v-if="editor" ref="editorPanel" class="card buying-doc-editor" tabindex="-1">
      <header class="buying-doc-toolbar"><div><h2>{{ editor.document.name && !String(editor.document.name).startsWith('new-') ? editor.document.name : t('New {type}', { type: editor.document.doctype.toLowerCase() }) }}</h2><p class="muted">{{ t(editor.document.doctype) }} · {{ t(editor.document.docstatus === 1 ? 'Submitted' : editor.document.docstatus === 2 ? 'Cancelled' : 'Draft') }}</p></div><button v-if="editor.document.supplier || editor.document.party_type === 'Supplier'" class="btn btn-outline" :disabled="locked" @click="emit('supplier-account', { name: editor.document.supplier || editor.document.party, supplier_name: editor.document.supplier_name || editor.document.supplier || editor.document.party })">{{ t('Open supplier account') }}</button><button class="btn btn-outline" :disabled="locked" @click="closeEditor">{{ t('Close document') }}</button></header>
      <div v-if="flow" class="buying-flow">
        <div class="buying-doc-toolbar"><h3>{{ t('Transaction flow') }}</h3><span>{{ t('Receive, invoice and settle') }}: {{ flow.percent }}%</span></div>
        <div class="buying-flow-meter" role="progressbar" :aria-label="t('Buying flow progress')" :aria-valuenow="flow.percent" aria-valuemin="0" aria-valuemax="100"><span :style="{ width: flow.percent + '%' }"></span></div>
        <ol class="buying-flow-stages"><li v-for="stage in flow.stages" :key="stage.label" :class="stage.state"><span class="flow-dot" aria-hidden="true"></span><strong>{{ t(stage.label) }}</strong><small>{{ t(({ complete: 'Complete', partial: 'Partial', draft: 'Draft', recorded: 'Recorded', unlinked: 'Not linked' })[stage.state]) }}<template v-if="stage.state === 'partial'"> {{ stage.percent }}%</template></small></li></ol>
        <p class="muted small">{{ t('Stages without documents are not marked complete. Orders can be received and billed in parts; the progress bar averages receiving, invoicing and settlement. Requests, quotations and receipts may be optional for a direct stock invoice.') }}</p>
        <div class="buying-flow-nodes"><button v-for="node in flow.nodes" :key="node.id" class="buying-flow-node" :class="{ current: node.name === editor.document.name && node.doctype === editor.document.doctype }" :disabled="locked || node.doctype === 'Journal Entry'" @click="openDocument(node.doctype, node.name)"><small>{{ t(node.doctype) }}</small><b>{{ node.name }}</b><span>{{ t(node.status) }}<template v-if="node.outstanding != null"> · {{ money(node.outstanding, node.currency || listing.currency) }}</template></span></button></div>
        <details v-if="flow.connections.length" class="buying-flow-connections" open><summary>{{ t('Document connections') }} ({{ flow.connections.length }})</summary><ul><li v-for="(edge, i) in flow.connections" :key="i"><b>{{ edge.from.split(':').slice(1).join(':') }}</b><span aria-hidden="true"> → </span><b>{{ edge.to.split(':').slice(1).join(':') }}</b></li></ul></details>
        <p v-if="flow.truncated" class="muted">{{ t('This is a limited view of a large transaction chain. Open a connected document to explore its remaining links.') }}</p>
      </div>
      <p v-else-if="flowLoading" class="muted">{{ t('Loading connected buying flow…') }}</p>
      <p v-if="flowError" class="buying-doc-error">{{ flowError }}</p>
      <form @submit.prevent="saveDocument">
        <fieldset :disabled="locked || !editable || session.offline">
          <div class="buying-doc-form-grid"><BuyingDocumentField v-for="field in mainFields" :key="field.name" v-model="editor.document[field.name]" :field="field" :doctype="editor.document.doctype" :profile="session.posProfile" :disabled="!editable || locked" @update:model-value="dirty = true" /></div>
          <details v-if="extraFields.length" class="buying-doc-extra"><summary>{{ t('More document details') }}</summary><div class="buying-doc-form-grid"><BuyingDocumentField v-for="field in extraFields" :key="field.name" v-model="editor.document[field.name]" :field="field" :doctype="editor.document.doctype" :profile="session.posProfile" :disabled="!editable || locked" @update:model-value="dirty = true" /></div></details>
          <section v-for="table in tables" :key="table.name" class="buying-doc-child-table">
            <div class="buying-doc-toolbar"><h3>{{ table.label }}</h3><button v-if="editable && !table.readonly && !(editor.document.doctype === 'Landed Cost Voucher' && table.name === 'items')" type="button" class="btn btn-outline" @click="addRow(table)">{{ t('Add {label}', { label: table.label.toLowerCase() }) }}</button></div>
            <details v-for="(row, index) in editor.document[table.name] || []" :key="row.name || row.localKey || index" class="buying-doc-row" :open="index === 0 || !row.name"><summary>{{ row.item_name || row.item_code || row.description || row.supplier || t('Row {number}', { number: index + 1 }) }}<span v-if="row.qty"> · {{ t('Qty') }} {{ row.qty }}</span><span v-if="row.amount != null"> · {{ money(row.amount, editor.document.currency || listing.currency) }}</span></summary><div class="buying-doc-form-grid"><BuyingDocumentField v-for="field in rowFields(table, true)" :key="field.name" v-model="row[field.name]" :field="field" :doctype="editor.document.doctype" :table="table.name" :row="row" :profile="session.posProfile" :disabled="!editable || table.readonly || locked" @update:model-value="dirty = true" /></div><details v-if="rowFields(table, false).length" class="buying-doc-extra"><summary>{{ t('More row details') }}</summary><div class="buying-doc-form-grid"><BuyingDocumentField v-for="field in rowFields(table, false)" :key="field.name" v-model="row[field.name]" :field="field" :doctype="editor.document.doctype" :table="table.name" :row="row" :profile="session.posProfile" :disabled="!editable || table.readonly || locked" @update:model-value="dirty = true" /></div></details><button v-if="editable && !table.readonly" type="button" class="btn btn-outline" @click="editor.document[table.name].splice(index, 1); dirty = true">{{ t('Remove row') }}</button></details>
            <p v-if="!editor.document[table.name]?.length" class="muted small">{{ t('No rows.') }}</p>
          </section>
        </fieldset>
        <div class="buying-doc-actions"><button v-if="editable" type="button" class="btn btn-outline" :disabled="locked || session.offline" @click="previewDocument">{{ t(editor.document.doctype === 'Landed Cost Voucher' ? 'Get receipt items and costs' : 'Recalculate') }}</button><a v-if="saved" class="btn btn-outline" :href="nativeUrl" target="_blank" rel="noopener">{{ t('Open in ERPNext') }}</a><a v-if="saved && editor.actions.print" class="btn btn-outline" :href="printUrl" target="_blank" rel="noopener">{{ t('Print document') }}</a><button v-if="editable" class="btn btn-primary" :disabled="locked || session.offline">{{ t('Save draft') }}</button><button v-if="editor.actions.submit && saved" type="button" class="btn btn-primary" :disabled="locked || dirty || session.offline" @click="takeAction('Submit')">{{ t('Submit document') }}</button><button v-for="action in editor.actions.workflow" :key="action" type="button" class="btn btn-primary" :disabled="locked || dirty || session.offline" @click="takeAction(action)">{{ t(action) }}</button><button v-if="editor.actions.amend" type="button" class="btn btn-outline" :disabled="locked || session.offline" @click="template(editor.document.doctype, { doctype: editor.document.doctype, name: editor.document.name, amend: true })">{{ t('Amend document') }}</button><button v-if="editor.actions.cancel" type="button" class="btn btn-outline" :disabled="locked || session.offline" @click="takeAction('Cancel')">{{ t('Cancel document') }}</button><button v-for="next in editor.actions.next" :key="next" type="button" class="btn btn-outline" :disabled="locked || session.offline" @click="makeNext(next)">{{ t('Create {type}', { type: next.toLowerCase() }) }}</button></div>
      </form>
      <p class="muted small">{{ t('Saving creates a draft. Submitting follows native stock, tax, accounting and approval rules. Save changes before taking the next action.') }}</p>
    </section>
    <details v-if="catalogue.reports?.length" class="card buying-doc-other"><summary>{{ t('Buying reports') }}</summary><div><a v-for="entry in catalogue.reports" :key="entry.name" class="btn btn-outline" :href="entry.route" target="_blank" rel="noopener">{{ t(entry.name) }}</a></div></details>
    <details v-if="catalogue.other_options.length" class="card buying-doc-other"><summary>{{ t('Other buying options available in ERPNext') }}</summary><p class="muted small">{{ t('Specialist setup and supplier evaluation pages open in the native ERPNext workspace.') }}</p><div><a v-for="entry in catalogue.other_options" :key="entry.name" class="btn btn-outline" :href="entry.route" target="_blank" rel="noopener">{{ t(entry.name) }}</a></div></details>
  </section>
</template>
<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { call, OfflineError } from '../api'
import { useSessionStore } from '../stores/session'
import { money } from '../format'
import { newId } from '../offline'
import { t } from '../i18n'
import BuyingDocumentField from './BuyingDocumentField.vue'
const emit = defineEmits(['supplier-account'])
const props = defineProps({ initialType: { type: String, default: 'Purchase Invoice' } })
const session = useSessionStore()
const catalogue = ref({ kinds: [], other_options: [] }), kind = ref(props.initialType)
const listing = ref({ rows: [], has_more: false }), start = ref(0), listLoading = ref(false)
const filters = ref({ search: '', status: '', from_date: '', to_date: '' })
const editor = ref(null), editorPanel = ref(null), dirty = ref(false), saved = ref(false), source = ref(null)
const flow = ref(null), flowLoading = ref(false), flowError = ref(''), error = ref(''), success = ref('')
const busy = ref(false), uncertain = ref(null), locked = computed(() => busy.value || Boolean(uncertain.value))
const attempts = new Map()
let context = 0, listVersion = 0, editorVersion = 0
const nativeUrl = computed(() => `/app/${String(editor.value?.document.doctype || '').toLowerCase().replace(/ /g, '-')}/${encodeURIComponent(editor.value?.document.name || '')}`)
const printUrl = computed(() => `/printview?doctype=${encodeURIComponent(editor.value?.document.doctype || '')}&name=${encodeURIComponent(editor.value?.document.name || '')}&trigger_print=0`)
const currentKind = computed(() => catalogue.value.kinds.find(entry => entry.name === kind.value))
const statusOptions = computed(() => [...new Set(['Draft', 'Submitted', 'Cancelled', ...(currentKind.value?.statuses || [])])])
const editable = computed(() => editor.value && editor.value.document.docstatus === 0 && (!saved.value || editor.value.actions.write))
const mainNames = new Set(['company', 'supplier', 'supplier_name', 'transaction_date', 'posting_date', 'schedule_date', 'due_date', 'bill_no', 'bill_date', 'currency', 'conversion_rate', 'set_warehouse', 'cost_center', 'party', 'party_type', 'payment_type', 'paid_from', 'paid_to', 'paid_amount', 'received_amount', 'mode_of_payment', 'update_stock', 'grand_total', 'outstanding_amount', 'naming_series', 'material_request_type', 'blanket_order_type'])
const rowNames = new Set(['item_code', 'item_name', 'qty', 'rate', 'amount', 'uom', 'stock_uom', 'conversion_factor', 'warehouse', 'schedule_date', 'serial_no', 'batch_no', 'expiry_date', 'supplier', 'description', 'charge_type', 'account_head', 'tax_amount', 'category', 'add_deduct_tax', 'reference_doctype', 'reference_name', 'allocated_amount', 'receipt_document_type', 'receipt_document'])
const mainFields = computed(() => (editor.value?.fields || []).filter(field => field.type !== 'Table' && (mainNames.has(field.name) || field.required)))
const extraFields = computed(() => (editor.value?.fields || []).filter(field => field.type !== 'Table' && !mainNames.has(field.name) && !field.required))
const tables = computed(() => (editor.value?.fields || []).filter(field => field.type === 'Table'))
const rowFields = (table, primary) => table.fields.filter(field => (rowNames.has(field.name) || field.required) === primary)
const api = (method, args = {}) => call(`esafepos.api.buying_documents.${method}`, { pos_profile: session.posProfile, ...args }, { timeout: 60000 })
async function initialize() {
  const version = ++context; editor.value = null; uncertain.value = null; error.value = ''; ++editorVersion
  if (session.offline) return
  try {
    const data = await api('catalogue')
    if (version !== context) return
    catalogue.value = data
    if (!data.kinds.some(entry => entry.name === kind.value)) kind.value = data.kinds[0]?.name || ''
    if (kind.value) await loadList(true)
  } catch (e) { if (version === context) error.value = e.message }
}
async function loadList(reset = false) {
  if (session.offline || !kind.value) return
  if (reset) start.value = 0
  const version = ++listVersion, current = context
  listLoading.value = true; error.value = ''
  try { const data = await api('list_documents', { doctype: kind.value, start: start.value, ...filters.value }); if (version === listVersion && current === context) listing.value = data }
  catch (e) { if (version === listVersion && current === context) error.value = e.message }
  finally { if (version === listVersion) listLoading.value = false }
}
function page(delta) { start.value = Math.max(0, start.value + delta); loadList() }
function discard() { return !dirty.value || window.confirm(t('Discard unsaved buying document changes?')) }
function changeKind(value) { if (locked.value || !discard()) return; kind.value = value; editor.value = null; dirty.value = false; flow.value = null; filters.value = { search: '', status: '', from_date: '', to_date: '' }; loadList(true) }
function closeEditor() { if (!discard()) return; ++editorVersion; editor.value = null; dirty.value = false; flow.value = null }
async function openDocument(doctype, name) {
  if (session.offline || locked.value || !discard()) return
  const version = ++editorVersion, current = context
  busy.value = true; error.value = ''; flowError.value = ''; flow.value = null; flowLoading.value = true
  try {
    const result = await api('get_document', { doctype, name })
    if (version !== editorVersion || current !== context) return
    editor.value = result; saved.value = true; source.value = null; dirty.value = false
    await nextTick(); editorPanel.value?.focus()
    try { const graph = await api('document_flow', { doctype, name }); if (version === editorVersion && current === context) flow.value = graph }
    catch (e) { if (version === editorVersion && current === context) flowError.value = e.message }
  } catch (e) { if (version === editorVersion && current === context) error.value = e.message }
  finally { if (version === editorVersion) { busy.value = false; flowLoading.value = false } }
}
async function template(doctype, from = null) {
  if (!discard()) return
  const version = ++editorVersion, current = context
  busy.value = true; error.value = ''
  try {
    const result = await api('document_template', { doctype, source: from })
    if (version !== editorVersion || current !== context) return
    editor.value = result; saved.value = false; source.value = from; dirty.value = false; flow.value = null
    await nextTick(); editorPanel.value?.focus()
  } catch (e) { if (version === editorVersion && current === context) error.value = e.message }
  finally { if (version === editorVersion) busy.value = false }
}
function createDocument() { template(kind.value) }
function makeNext(doctype) { template(doctype, { doctype: editor.value.document.doctype, name: editor.value.document.name }) }
function addRow(table) {
  if (!editor.value.document[table.name]) editor.value.document[table.name] = []
  const row = { localKey: newId() }
  for (const field of table.fields) {
    if (field.default === 'Today') row[field.name] = catalogue.value.today
    else if (field.default != null && !String(field.default).includes(':')) row[field.name] = ['Currency', 'Float', 'Int', 'Percent', 'Check'].includes(field.type) ? Number(field.default) : field.default
  }
  editor.value.document[table.name].push(row); dirty.value = true
}
function values() {
  const clean = (doc, fields) => Object.fromEntries(fields.filter(field => !field.readonly).map(field => [field.name, field.type === 'Table' ? (doc[field.name] || []).map(row => ({ name: row.name || null, _row_key: row._row_key || null, ...clean(row, field.fields) })) : doc[field.name] ?? null]))
  return clean(editor.value.document, editor.value.fields)
}
async function previewDocument(event) {
  if (locked.value || session.offline || !event.currentTarget.closest('form').reportValidity()) return
  const doc = editor.value.document, current = context
  busy.value = true; error.value = ''
  try {
    const result = await api('preview_document', { doctype: doc.doctype, name: saved.value ? doc.name : null, modified: saved.value ? doc.modified : null, values: values(), source: source.value, supplier: doc.supplier || null })
    if (current === context) { editor.value = result; dirty.value = true }
  } catch (e) { if (current === context) error.value = e.message }
  finally { busy.value = false }
}
async function mutate(method, args) {
  if (locked.value || session.offline) return
  const signature = JSON.stringify({ profile: session.posProfile, method, args })
  if (!attempts.has(signature)) attempts.set(signature, newId())
  const current = context
  busy.value = true; error.value = ''; success.value = ''
  try {
    const result = await api(method, { ...args, idempotency_key: attempts.get(signature) })
    if (current !== context) return
    attempts.delete(signature); uncertain.value = null
    editor.value = result; saved.value = true; dirty.value = false; source.value = null
    success.value = t('Buying document {name} updated.', { name: result.document.name }); await loadList()
    try { flow.value = await api('document_flow', { doctype: result.document.doctype, name: result.document.name }) } catch (e) { flowError.value = e.message }
  } catch (e) { if (current === context) { error.value = e.message; if (e instanceof OfflineError) uncertain.value = { method, args } } }
  finally { busy.value = false }
}
function saveDocument() {
  const doc = editor.value.document
  mutate('save_document', { doctype: doc.doctype, name: saved.value ? doc.name : null, modified: saved.value ? doc.modified : null, values: values(), source: source.value, supplier: doc.supplier || null })
}
function takeAction(action) {
  if (action === 'Cancel' && !window.confirm(t('Cancel this document? Native linked-document and accounting rules will be checked.'))) return
  const doc = editor.value.document
  mutate('document_action', { doctype: doc.doctype, name: doc.name, modified: doc.modified, action })
}
async function retry() { const request = uncertain.value; if (!request || busy.value || session.offline) return; uncertain.value = null; await mutate(request.method, request.args) }
watch(() => session.posProfile, initialize, { immediate: true })
watch(() => props.initialType, value => { if (!locked.value) changeKind(value) })
watch(() => session.offline, value => { if (!value) { if (!catalogue.value.kinds.length) initialize(); else loadList() } })
defineExpose({ openDocument, locked, canLeave: () => { if (locked.value || !discard()) return false; dirty.value = false; return true } })
onUnmounted(() => { ++context; ++editorVersion; ++listVersion })
</script>
<style scoped>
.buying-documents { display: grid; gap: 16px; min-width: 0; }
h2 { margin: 0; font-size: 19px; } h3 { font-size: 15px; margin: 0; } p { line-height: 1.6; font-size: 12px; } .muted { color: var(--text-muted); } .small { font-size: 11px; }
.buying-doc-toolbar { display: flex; gap: 14px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
.buying-doc-toolbar p { margin: 6px 0 0; }
.buying-doc-kinds, .buying-doc-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.buying-doc-kinds .btn { font-size: 12px; }
.buying-doc-filters { padding: 16px; display: grid; gap: 12px; grid-template-columns: minmax(180px, 2fr) repeat(3, minmax(120px, 1fr)) auto; align-items: end; }
label, :deep(.buying-doc-field) { display: flex; flex-direction: column; gap: 6px; font-size: 12px; font-weight: 600; min-width: 0; position: relative; }
input, select, :deep(input:not([type=checkbox])), :deep(select), :deep(textarea) { width: 100%; min-width: 0; min-height: 40px; box-sizing: border-box; border: 1px solid var(--border); border-radius: 8px; padding: 9px 10px; color: var(--text); background: var(--input-bg); font: inherit; font-size: 13px; }
:deep(input[type=checkbox]) { width: 18px; height: 18px; accent-color: var(--brand); }
:deep(.buying-doc-field.wide) { grid-column: 1 / -1; }
:deep(.buying-doc-hint) { font-size: 10px; font-weight: 400; color: var(--text-muted); }
:deep(.buying-doc-suggestions) { display: grid; max-height: 180px; overflow: auto; background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; }
:deep(.buying-doc-suggestions button) { padding: 10px; text-align: start; border: 0; border-bottom: 1px solid var(--border); background: transparent; color: var(--text); cursor: pointer; }
.buying-doc-list, .buying-doc-editor { padding: 18px; min-width: 0; }
.buying-doc-table-wrap { overflow: auto; } table { border-collapse: collapse; width: 100%; white-space: nowrap; font-size: 12px; }
th, td { padding: 13px 10px; border-bottom: 1px solid var(--border); text-align: start; } th { background: var(--surface-2); font-weight: 600; color: var(--text-muted); } td small { display: block; margin-top: 5px; color: var(--text-muted); }
.numeric { text-align: end; font-variant-numeric: tabular-nums; }
.invoice-link { background: none; border: 0; padding: 0; font: inherit; color: var(--brand-dark); text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.buying-doc-status { font-size: 11px; } .cancelled { color: var(--red); } .buying-doc-empty { padding: 25px; text-align: center; color: var(--text-muted); }
.buying-doc-pagination { display: flex; align-items: center; gap: 14px; justify-content: flex-end; margin-top: 16px; font-size: 11px; color: var(--text-muted); }
.buying-doc-form-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-top: 16px; }
fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
.buying-doc-extra { margin: 18px 0; } summary { cursor: pointer; font-size: 12px; font-weight: 600; line-height: 1.6; }
.buying-doc-child-table { margin: 24px 0; padding-top: 20px; border-top: 1px solid var(--border); }
.buying-doc-row { margin-top: 10px; padding: 14px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; }
.buying-doc-row > button { margin-top: 12px; }
.buying-doc-error, :deep(.buying-doc-field-error) { color: var(--red); font-size: 12px; } .buying-doc-error, .buying-doc-success { padding: 12px 16px; margin: 0; background: var(--card-bg); border-inline-start: 3px solid var(--red); } .buying-doc-success { border-color: var(--brand); }
.buying-flow { margin: 22px 0; padding: 18px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface-2); }
.buying-flow-meter { height: 6px; background: var(--border); border-radius: 8px; overflow: hidden; margin: 16px 0 20px; } .buying-flow-meter span { display: block; height: 100%; background: var(--brand); }
.buying-flow-stages { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); list-style: none; padding: 0; margin: 0; }
.buying-flow-stages li { display: grid; gap: 6px; position: relative; font-size: 12px; padding: 0 6px 10px 0; color: var(--text-muted); }
.buying-flow-stages li::before { content: ''; position: absolute; height: 1px; left: 12px; right: 0; top: 6px; background: var(--border); }
.flow-dot { width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--border); box-sizing: border-box; background: var(--card-bg); z-index: 1; }
.complete .flow-dot { background: var(--brand); border-color: var(--brand); } .partial .flow-dot, .draft .flow-dot { border-color: var(--brand); } .complete strong { color: var(--text); }
.buying-flow-stages small { font-size: 10px; }
.buying-flow-nodes { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; } .buying-flow-node { display: grid; gap: 6px; text-align: start; padding: 12px; border: 1px solid var(--border); border-radius: 8px; background: var(--card-bg); color: var(--text); cursor: pointer; min-width: 150px; } .buying-flow-node small, .buying-flow-node span { font-size: 10px; color: var(--text-muted); } .buying-flow-node b { font-size: 12px; } .buying-flow-node.current { border-color: var(--brand); } .buying-flow-connections { margin-top: 18px; } .buying-flow-connections ul { padding-inline-start: 18px; font-size: 11px; line-height: 1.8; overflow-wrap: anywhere; }
.buying-doc-other { padding: 16px; } .buying-doc-other > div { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
:deep(:focus-visible), button:focus-visible, summary:focus-visible, input:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
@media (max-width: 1050px) { .buying-doc-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); } .buying-doc-form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 600px) { .buying-doc-form-grid { grid-template-columns: minmax(0, 1fr); } .buying-doc-list, .buying-doc-editor, .buying-flow { padding: 12px; } .buying-flow-stages { display: flex; gap: 0; overflow: auto; } .buying-flow-stages li { min-width: 86px; } .buying-flow-node { min-width: 0; flex: 1 1 130px; } .buying-doc-pagination { gap: 8px; } .buying-doc-pagination span { display: none; } }
</style>
