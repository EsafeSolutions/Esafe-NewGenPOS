<template>
  <div v-if="current || printJob" class="operation-topline" role="progressbar"
    :aria-label="current ? t(current.label) : t('Print job in progress…')"
    :aria-valuetext="t('In progress')"><span /></div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { processingOperations } from '../processing'
import { t } from '../i18n'
const props = defineProps({ jobs: { type: Array, default: () => [] } })
const now = ref(Date.now())
// Avoid flashing the activity line for instant lookups, while timing from the
// actual start. Persistent server/print queues have their own progress state.
const timer = setInterval(() => { now.value = Date.now() }, 200)
onBeforeUnmount(() => clearInterval(timer))
const visible = computed(() => processingOperations.filter(operation => now.value - operation.startedAt >= 600))
const current = computed(() => visible.value[0])
const activePrints = computed(() => props.jobs.filter(job => job.role !== 'drawer' && ['queued', 'preparing', 'submitting', 'submitted'].includes(job.state)))
const printJob = computed(() => activePrints.value[0])
</script>

<style scoped>
.operation-topline { position: fixed; inset-block-start: 0; inset-inline: 0; height: 3px; overflow: hidden; z-index: 2700; pointer-events: none; background: var(--surface-2); }
.operation-topline span { display: block; height: 100%; width: 35%; background: var(--brand); animation: operation-travel 1.4s ease-in-out infinite alternate; }
@keyframes operation-travel { to { transform: translateX(185%); } }
@media (prefers-reduced-motion: reduce) { .operation-topline span { animation: none; margin-inline: auto; } }
@media print { .operation-topline { display: none; } }
</style>
