<template>
  <section class="pending-shift-notice" :aria-label="t('Previous shift posting')">
    <div class="pending-copy" role="status">
      <strong>{{ t('Previous shift saved — posting pending') }}</strong>
      <p>{{ state.new_shift_blocked ? t('A manager can allow the next shift while the previous posting is reviewed. Your saved sales and closing counts stay with the previous shift.') : t('You can open your next shift below. The previous shift keeps its sales and closing counts while posting is resolved separately.') }}</p>
      <p v-if="!manager && state.new_shift_blocked">{{ t('Ask your manager to allow the next shift.') }}</p>
    </div>
    <ForceCloseShift v-if="state.new_shift_blocked" :key="sessionName" :session-name="sessionName" :state="state" @released="$emit('released')" />
    <details v-if="manager" class="manager-posting" @toggle="detailsOpen = $event.target.open">
      <summary>{{ t('Manager posting details and repairs') }}</summary>
      <ShiftClosingHelp v-if="detailsOpen" :state="state" :session-name="sessionName" manager />
    </details>
  </section>
</template>
<script setup>
import ForceCloseShift from './ForceCloseShift.vue'
import ShiftClosingHelp from './ShiftClosingHelp.vue'
import { t } from '../i18n'
import { ref } from 'vue'
const detailsOpen = ref(false)
defineProps({ state: { type: Object, required: true }, sessionName: String, manager: Boolean })
defineEmits(['released'])
</script>
<style scoped>
.pending-shift-notice { margin-bottom: 14px; }
.pending-copy { padding: 14px; border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface-2); line-height: 1.5; }
.pending-copy p { margin: 8px 0 0; font-size: 13px; }
.manager-posting { margin-top: 12px; }
summary { cursor: pointer; font-size: 13px; font-weight: 600; }
.manager-posting[open] > summary { margin-bottom: 12px; }
</style>
