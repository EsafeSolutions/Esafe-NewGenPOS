<template>
  <section class="card expiry-panel" :aria-label="t('Stock expiry')">
    <h2>{{ t('Stock expiry') }}</h2>
    <p class="muted">{{ t('On-hand batch stock, earliest expiry first. Configure batch tracking and expiry on the item in ERPNext before receiving goods.') }}</p>
    <form class="expiry-filters" @submit.prevent="load()">
      <label>{{ t('Warn within days') }}<input v-model.number="days" type="number" min="0" max="3650" required /></label>
      <label>{{ t('Status') }}<select v-model="status" :aria-label="t('Status')"><option value="">{{ t('All') }}</option><option v-for="value in ['Expired', 'Expiring soon', 'Valid']" :key="value">{{ value }}</option></select></label>
      <button class="btn btn-outline" :disabled="busy || session.offline">{{ t('Refresh') }}</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="busy" role="status">{{ t('Loading…') }}</p>
    <p v-if="asOf" class="muted">{{ t('As of') }} {{ asOf }} · {{ t('Quantities are on hand; open POS sales may still reserve stock.') }}</p>
    <div class="expiry-scroll"><table><thead><tr><th>{{ t('Item') }}</th><th>{{ t('Batch') }}</th><th>{{ t('Warehouse') }}</th><th>{{ t('Quantity') }}</th><th>{{ t('Manufacturing date') }}</th><th>{{ t('Expiry date') }}</th><th>{{ t('Status') }}</th></tr></thead>
      <tbody><tr v-for="row in visible" :key="row.name + row.warehouse" :class="{ expired: row.status === 'Expired' }"><td :data-label="t('Item')">{{ row.item }}</td><td :data-label="t('Batch')"><a :href="'/app/batch/' + encodeURIComponent(row.name)" target="_blank" rel="noopener">{{ row.name }}</a><small v-if="row.disabled"> · {{ t('Blocked') }}</small></td><td :data-label="t('Warehouse')">{{ row.warehouse }}</td><td :data-label="t('Quantity')">{{ row.qty }}</td><td :data-label="t('Manufacturing date')">{{ row.manufacturing_date || '—' }}</td><td :data-label="t('Expiry date')">{{ row.expiry_date }}</td><td :data-label="t('Status')">{{ t(row.status) }}</td></tr></tbody></table></div>
    <p v-if="!busy && !error && !visible.length">{{ t('No matching stock in the loaded batches.') }}</p>
    <button v-if="next !== null" class="btn btn-outline" :disabled="busy || session.offline" @click="load(true)">{{ t('Load more batches') }}</button>
    <p class="muted">{{ t('Use ERPNext Batch to correct dates with native write permission. Quarantine, supplier returns and write-offs use native stock documents and retain the original batch.') }}</p>
  </section>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { call } from '../api'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const session = useSessionStore()
const rows = ref([]), days = ref(30), status = ref(''), busy = ref(false), error = ref(''), next = ref(null), asOf = ref(''), appliedDays = ref(30)
const visible = computed(() => rows.value.filter(row => !status.value || row.status === status.value))
let generation = 0
async function load(more = false) {
  const token = ++generation
  if (!more) { rows.value = []; next.value = null; asOf.value = ''; appliedDays.value = days.value }
  if (!session.posProfile || session.offline) { busy.value = false; error.value = t('A connection is required to check stock expiry.'); return }
  const profile = session.posProfile
  busy.value = true; error.value = ''
  try {
    const result = await call('esafepos.api.expiry.stock_expiry', { pos_profile: profile, warning_days: appliedDays.value, start: more ? next.value : 0 })
    if (token !== generation || profile !== session.posProfile) return
    rows.value = more ? [...rows.value, ...result.rows] : result.rows
    next.value = result.next_start; asOf.value = result.as_of
  } catch (e) { if (token === generation) error.value = e.message }
  finally { if (token === generation) busy.value = false }
}
watch(() => [session.posProfile, session.offline], () => load(), { immediate: true })
</script>

<style scoped>
.expiry-panel { display: grid; gap: 16px; padding: 18px; }
h2, p { margin: 0; }
.expiry-filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; }
label { display: grid; gap: 6px; }
input { max-width: 150px; }
.expiry-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
th, td { padding: 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }
.expired { color: var(--red); }
@media (max-width: 700px) {
  table, tbody { display: block; }
  thead { display: none; }
  tr { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 16px 0; border-bottom: 1px solid var(--border); }
  td { display: block; border: 0; padding: 0; white-space: normal; overflow-wrap: anywhere; }
  td::before { content: attr(data-label); display: block; color: var(--text-muted); font-size: 11px; margin-bottom: 4px; }
}
</style>
