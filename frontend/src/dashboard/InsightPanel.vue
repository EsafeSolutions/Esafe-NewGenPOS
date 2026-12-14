<template>
  <section class="insight-panel" :class="[{ 'metric-card': metric, 'selling-value-card': panel.key === 'stock_selling_value' }, panel.tone]" :aria-label="panel.title">
    <div class="panel-heading"><h2><Icon :name="icon" :size="metric ? 22 : 19" />{{ panel.title }}</h2><button class="expand-button" :aria-label="`Expand ${panel.title}`" @click="$emit('expand', panel.key)">Expand <Icon name="detail" :size="13" /></button></div>
    <strong v-if="metric" class="metric-value"><template v-if="panel.unit === 'money'"><small class="metric-currency">{{ currency }}</small> {{ number(panel.value) }}</template><template v-else>{{ valueText(panel, currency) }}</template></strong>
    <ReportChart v-else-if="panel.chart" :rows="panel.rows" :currency="currency" :title="panel.title" />
    <template v-else>
      <strong v-if="['profit', 'posted_gross_profit', 'cheques_given', 'cheques_received', 'collections', 'supplier_payments'].includes(panel.key)" class="metric-value list-total">{{ valueText(panel, currency) }}</strong>
      <p v-if="!panel.rows.length" class="empty-state">No records for these filters.</p>
      <div v-for="(row, index) in panel.rows" :key="index" class="preview-row">
        <div><strong>{{ row.label || row.reference_no || row.name || row.party || row.item || row.account || row.date }}</strong><small v-if="row.date || row.warehouse || row.status || row.party">{{ [row.party, row.date, row.warehouse, row.status].filter(Boolean).join(' · ') }}</small><div v-if="['payments', 'expense_breakdown'].includes(panel.key)" class="payment-track"><i :style="{ width: `${Math.abs(Number(row.amount)) / paymentMax * 100}%` }" /></div></div>
        <strong v-if="row.available !== undefined" :class="{ 'warning-text': row.available <= 0 }">{{ number(row.available) }} {{ row.uom }}</strong>
        <strong v-else-if="row.qty !== undefined && panel.key !== 'profit'">{{ number(row.qty) }} {{ row.uom }}</strong>
        <strong v-else>{{ money(row.amount, row.currency || currency) }}</strong>
      </div>
      <small v-if="panel.total > panel.rows.length" class="record-count">{{ panel.total }} records · Expand to see all</small>
    </template>
    <p v-if="panel.note" class="panel-note">{{ panel.note }}</p>
  </section>
</template>
<script setup>
import { computed } from 'vue'
import Icon from '../components/Icon.vue'
import ReportChart from './ReportChart.vue'
import { money, number, valueText } from './format'
const props = defineProps({ panel: Object, currency: String, metric: Boolean })
const paymentMax = computed(() => Math.max(1, ...props.panel.rows.map(r => Math.abs(Number(r.amount) || 0))))
defineEmits(['expand'])
const icon = computed(() => ({ returns: 'return', purchase_returns: 'return', sales: 'tag', purchases: 'store', net_sales: 'cash', net_purchases: 'cash', out_of_stock: 'warning', low_stock: 'warning', cash: 'cash', bank: 'bank', receivable: 'person', payable: 'company', sales_trend: 'report', purchase_trend: 'report', payments: 'card', cheques_given: 'card', cheques_received: 'card' }[props.panel.key] || 'grid'))
</script>
