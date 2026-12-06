<template>
  <div class="processing-progress" :aria-busy="true">
    <div class="processing-heading"><strong role="status">{{ label }}</strong><span class="processing-elapsed" aria-hidden="true">{{ t('{n}s elapsed', { n: seconds }) }}</span></div>
    <div class="processing-track" role="progressbar" :aria-label="label" :aria-valuetext="t('In progress')"><span /></div>
    <p v-if="detail">{{ detail }}</p>
    <p v-else-if="seconds >= 15">{{ t('Still working. Please keep this screen open and wait for the result.') }}</p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { t } from '../i18n'
const props = defineProps({ label: { type: String, required: true }, detail: String, startedAt: { type: Number, default: () => Date.now() } })
const now = ref(Date.now())
const seconds = computed(() => Math.max(0, Math.floor((now.value - props.startedAt) / 1000)))
const timer = setInterval(() => { now.value = Date.now() }, 1000)
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.processing-progress { padding: 12px 14px; background: var(--card-bg); border: 1px solid var(--border); border-radius: var(--radius); min-width: 0; text-align: start; color: var(--text); }
.processing-heading { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 5px 12px; font-size: 13px; line-height: 1.5; }
.processing-elapsed { color: var(--text-muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.processing-track { overflow: hidden; position: relative; height: 5px; border-radius: 4px; background: var(--surface-2); margin-top: 9px; }
.processing-track span { display: block; width: 35%; height: 100%; border-radius: inherit; background: var(--brand); animation: processing-sweep 1.4s ease-in-out infinite alternate; }
p { margin: 8px 0 0; color: var(--text-muted); font-size: 12px; line-height: 1.5; }
@keyframes processing-sweep { from { transform: translateX(0); } to { transform: translateX(185%); } }
@media (prefers-reduced-motion: reduce) { .processing-track span { animation: none; margin-inline: auto; opacity: .7; } }
@media print { .processing-progress { display: none !important; } }
</style>
