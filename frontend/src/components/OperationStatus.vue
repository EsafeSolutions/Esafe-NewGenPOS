<template>
  <aside v-if="current || printJob" class="operation-status" :aria-label="t('Processing status')">
    <ProcessingProgress v-if="current" :key="current.id" :label="t(current.label)" :detail="current.detail ? t(current.detail) : ''" :started-at="current.startedAt" />
    <ProcessingProgress v-else :key="printJob.key" :label="t('Print job in progress…')" :detail="t('Waiting for the print queue. Windows job status does not confirm paper output. Check Printing → Print jobs if it takes longer than expected.')" :started-at="printJob.createdAt || now" />
  </aside>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import ProcessingProgress from './ProcessingProgress.vue'
import { processingOperations } from '../processing'
import { t } from '../i18n'
const props = defineProps({ jobs: { type: Array, default: () => [] } })
const now = ref(Date.now())
// Avoid flashing a progress card for instant lookups, while timing from the
// actual start. Persistent server/print queues have their own progress state.
const timer = setInterval(() => { now.value = Date.now() }, 200)
onBeforeUnmount(() => clearInterval(timer))
const visible = computed(() => processingOperations.filter(operation => now.value - operation.startedAt >= 600))
const current = computed(() => visible.value[0])
const activePrints = computed(() => props.jobs.filter(job => job.role !== 'drawer' && ['queued', 'preparing', 'submitting', 'submitted'].includes(job.state)))
const printJob = computed(() => activePrints.value[0])
</script>

<style scoped>
.operation-status { position: fixed; inset-inline-end: 18px; bottom: 76px; width: min(380px, calc(100vw - 28px)); z-index: 2600; pointer-events: none; box-shadow: var(--shadow); border-radius: var(--radius); overflow-wrap: anywhere; }
@media (max-width: 540px) { .operation-status { inset-inline-end: 14px; bottom: 76px; } }
@media print { .operation-status { display: none !important; } }
</style>
