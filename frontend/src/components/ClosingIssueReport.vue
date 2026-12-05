<template>
  <section class="issue-report" :aria-label="t('Shift blocking issues report')">
    <button class="btn btn-outline" :disabled="busy || session.offline" @click="load">{{ busy ? t('Scanning shift…') : t('Generate ERPNext repair report') }}</button>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="report">
      <header class="report-heading">
        <div><h3>{{ t('Shift blocking issues report') }} · {{ report.session }}</h3><p>{{ report.company }} · {{ report.pos_profile }} · {{ report.generated_at }}</p></div>
        <button class="btn btn-outline btn-sm" :disabled="busy" @click="download">{{ t('Download repair report (CSV)') }}</button>
      </header>
      <p>{{ t('{n} unposted invoices scanned', { n: report.invoice_count }) }} · {{ t('{n} invoice lines need attention', { n: report.rows.length }) }}</p>
      <p>{{ t('Review findings are possible causes. Saved ERPNext errors below show failures actually reported during closing.') }}</p>
      <p class="muted">{{ report.limitations }}</p>
      <p v-for="note in report.notes" :key="note" role="status">{{ note }}</p>
      <details v-if="report.saved_errors.length" open>
        <summary>{{ t('Saved ERPNext closing errors') }}</summary>
        <p v-for="(message, index) in report.saved_errors" :key="index" class="report-error">{{ plainText(message) }}</p>
      </details>
      <label class="report-filter">{{ t('Show findings') }}
        <select v-model="filter"><option value="all">{{ t('All findings') }}</option><option value="blocker">{{ t('Confirmed setup blockers') }}</option><option value="review">{{ t('Needs review') }}</option><option value="unchecked">{{ t('Checks not completed') }}</option></select>
      </label>
      <p v-if="!visibleRows.length">{{ t('No findings in this selection. Check saved errors and scan limitations before retrying closing.') }}</p>
      <ol class="report-rows">
        <li v-for="(row, index) in visibleRows" :key="index" class="report-row">
          <h4><a :href="formLink('Item', row.item_code)" target="_blank" rel="noopener">{{ row.item_name || row.item_code }} · {{ row.item_code }}</a></h4>
          <p><a :href="formLink('POS Invoice', row.invoice)" target="_blank" rel="noopener">{{ row.invoice }}</a> · {{ row.posting_date }} {{ row.posting_time }} · {{ row.warehouse || t('No warehouse') }} · {{ row.source }}</p>
          <dl class="report-values">
            <dt>{{ t('Sold quantity in stock units') }}</dt><dd>{{ row.stock_qty }} {{ row.stock_uom }}</dd>
            <dt>{{ t('Net sold price per stock unit') }}</dt><dd>{{ amount(row.selling_rate) }}</dd>
            <dt>{{ t('Historical quantity before invoice') }}</dt><dd>{{ row.historical_qty ?? t('Not checked') }}</dd>
            <dt>{{ t('Historical valuation per stock unit') }}</dt><dd>{{ amount(row.historical_rate) }}</dd>
            <dt>{{ t('Item fallback valuation') }}</dt><dd>{{ amount(row.item_valuation_rate) }}</dd>
          </dl>
          <ul class="report-findings"><li v-for="finding in row.findings.filter(f => filter === 'all' || f.severity === filter)" :key="finding.code">
            <strong>{{ severityLabel(finding.severity) }}: {{ finding.message }}</strong>
            <p>{{ finding.action }}</p>
            <a :href="findingLink(finding, row)" target="_blank" rel="noopener">{{ t('Open in ERPNext') }} · {{ finding.doctype }}</a>
          </li></ul>
        </li>
      </ol>
      <p>{{ t('Repair the source records in ERPNext, regenerate this report, then use Check and retry closing. This report does not change stock, item costs, invoices or accounting settings.') }}</p>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { call } from '../api'
import { money, plainText } from '../format'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const props = defineProps({ sessionName: { type: String, required: true } })
const session = useSessionStore()
const report = ref(null), busy = ref(false), error = ref(''), filter = ref('all')
const visibleRows = computed(() => (report.value?.rows || []).filter(row => filter.value === 'all' || row.findings.some(f => f.severity === filter.value)))
function amount(value) { return value == null ? t('Not checked') : money(value, report.value.currency) }
function severityLabel(value) { return t(value === 'blocker' ? 'Setup blocker' : value === 'unchecked' ? 'Not checked' : 'Review') }
function formLink(doctype, name) { return `/app/${doctype.toLowerCase().replaceAll(' ', '-')}/${encodeURIComponent(name || '')}` }
function findingLink(finding, row) {
  if (finding.doctype === 'Stock Ledger') return `/app/query-report/Stock%20Ledger?${new URLSearchParams({ item_code: row.item_code, warehouse: row.warehouse, company: report.value.company, from_date: row.posting_date, to_date: row.posting_date })}`
  return formLink(finding.doctype, finding.name)
}
async function load() {
  if (busy.value || session.offline) return
  const name = props.sessionName
  busy.value = true
  error.value = ''
  report.value = null
  try {
    const result = await call('esafepos.api.closing_report.get_report', { session: name }, { timeout: 120000 })
    if (name === props.sessionName) { report.value = result; filter.value = 'all' }
  } catch (e) { if (name === props.sessionName) error.value = e.message }
  finally { busy.value = false }
}
function csvCell(value) {
  let text = plainText(String(value ?? ''))
  if (/^[\s]*[=+\-@]|^[\t\r\n]/.test(text)) text = "'" + text
  return '"' + text.replaceAll('"', '""') + '"'
}
function download() {
  const headers = ['Session', 'Company', 'Outlet', 'Generated at', 'Invoice', 'Posting date', 'Item code', 'Item name', 'Warehouse', 'Source', 'Stock quantity', 'Stock UOM', 'Net sold price per stock unit', 'Historical quantity', 'Historical valuation', 'Item fallback valuation', 'Currency', 'Severity', 'Issue', 'ERPNext repair action', 'ERPNext link']
  const lines = [headers]
  for (const row of report.value.rows) for (const finding of row.findings) {
    lines.push([report.value.session, report.value.company, report.value.pos_profile, report.value.generated_at, row.invoice, row.posting_date + ' ' + row.posting_time, row.item_code, row.item_name, row.warehouse, row.source, row.stock_qty, row.stock_uom, row.selling_rate, row.historical_qty, row.historical_rate, row.item_valuation_rate, report.value.currency, severityLabel(finding.severity), finding.message, finding.action, new URL(findingLink(finding, row), location.origin).href])
  }
  for (const message of report.value.saved_errors) lines.push([report.value.session, report.value.company, report.value.pos_profile, report.value.generated_at, ...Array(13).fill(''), 'Saved ERPNext error', message, 'Review the named document in ERPNext; retry closing after repair.', ''])
  for (const note of [report.value.limitations, ...report.value.notes]) lines.push([report.value.session, report.value.company, report.value.pos_profile, report.value.generated_at, ...Array(13).fill(''), 'Scan note', note, '', ''])
  const url = URL.createObjectURL(new Blob(['\uFEFF' + lines.map(line => line.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `closing-repair-${report.value.session}.csv`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
watch(() => props.sessionName, () => { report.value = null; error.value = '' })
</script>

<style scoped>
.issue-report { margin-top: 14px; border-top: 1px solid var(--border); padding-top: 14px; display: grid; gap: 12px; min-width: 0; }
.issue-report p, h3, h4 { margin: 0; }
h3 { font-size: 16px; } h4 { font-size: 14px; }
.report-heading { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 12px; align-items: start; }
.report-heading p { font-size: 12px; color: var(--text-muted); }
button { justify-self: start; white-space: normal; max-width: 100%; }
.report-filter { display: grid; gap: 5px; max-width: 300px; }
.report-filter select { min-width: 0; width: 100%; }
.report-rows { padding-left: 22px; margin: 0; }
.report-row { border-top: 1px solid var(--border); padding: 14px 0; }
.report-row > p { margin-top: 6px; font-size: 12px; }
.report-values { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 5px 12px; font-size: 12px; }
dt { color: var(--text-muted); } dd { margin: 0; }
.report-findings { padding-left: 18px; display: grid; gap: 12px; }
.report-error { white-space: pre-wrap; margin-top: 10px !important; }
a { color: var(--brand-dark); } .muted { font-size: 12px; }
@media (max-width: 540px) { .report-values { grid-template-columns: 1fr; } dd { margin-bottom: 5px; } }
</style>
