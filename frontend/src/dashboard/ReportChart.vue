<template>
  <div v-if="rows.length" class="report-chart">
    <svg viewBox="0 0 360 132" role="img" :aria-label="label" preserveAspectRatio="none">
      <path v-for="y in [12, 44, 76, 108]" :key="y" :d="`M8 ${y}H352`" class="chart-grid" />
      <path :d="area" class="chart-area" />
      <polyline :points="points" class="chart-line" />
      <circle v-for="(p, i) in coords" :key="i" :cx="p.x" :cy="p.y" r="3.5" class="chart-dot"><title>{{ rows[i].date }}: {{ money(rows[i].amount, currency) }}</title></circle>
    </svg>
    <div class="chart-labels"><span>{{ rows[0].date }}</span><span>{{ money(max, currency) }} peak</span><span>{{ rows.at(-1).date }}</span></div>
    <details><summary>View chart figures</summary><div v-for="r in rows" :key="r.date" class="simple-row"><span>{{ r.date }}</span><strong>{{ money(r.amount, currency) }}</strong></div></details>
  </div>
  <p v-else class="empty-state">No activity for these filters.</p>
</template>
<script setup>
import { computed } from 'vue'
import { money } from './format'
const props = defineProps({ rows: { type: Array, default: () => [] }, currency: String, title: String })
const max = computed(() => Math.max(0, ...props.rows.map(r => Number(r.amount))))
const min = computed(() => Math.min(0, ...props.rows.map(r => Number(r.amount))))
const coords = computed(() => props.rows.map((r, i) => ({ x: props.rows.length === 1 ? 180 : 8 + i * 344 / (props.rows.length - 1), y: 108 - (Number(r.amount) - min.value) / (max.value - min.value || 1) * 96 })))
const points = computed(() => coords.value.map(p => `${p.x},${p.y}`).join(' '))
const area = computed(() => coords.value.length ? `M${coords.value[0].x},108 L${coords.value.map(p => `${p.x},${p.y}`).join(' L')} L${coords.value.at(-1).x},108 Z` : '')
const label = computed(() => `${props.title}: ${props.rows.map(r => `${r.date}: ${money(r.amount, props.currency)}`).join('; ')}`)
</script>
