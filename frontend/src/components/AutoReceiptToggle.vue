<template>
  <label class="auto-receipt" :title="modeDescription">
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9V3h12v6M6 18H3V9h18v9h-3M6 14h12v7H6zM17 12h1" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg>
    <span>{{ t(enabled ? 'Auto print: On' : 'Manual print: Off') }}</span>
    <input ref="switchInput" type="checkbox" role="switch" class="squash-switch" :checked="enabled" :disabled="disabled || busy" :aria-label="t('Auto print receipt')" :aria-description="modeDescription" @change="toggle" />
  </label>
  <Teleport to="body">
    <dialog ref="helpDialog" class="auto-print-help" :aria-labelledby="titleId" @cancel.prevent="close" @close="restoreFocus">
      <header><h2 :id="titleId">{{ t('Connect receipt printing') }}</h2><button type="button" class="btn btn-ghost btn-icon" :aria-label="t('Close printing help')" @click="close">×</button></header>
      <p>{{ t('Auto print stays off until this till is ready. No test receipt will be printed.') }}</p>
      <ol>
        <li>{{ t('Install and start ESAFE Printer Manager on this computer.') }}</li>
        <li>{{ t('In the manager’s Settings, install its local certificate after reviewing the trust prompt.') }}</li>
        <li>{{ t('Select Connect below. Allow browser local-network access and approve this website in the manager.') }}</li>
        <li>{{ t('In POS Printing, enable ESAFE silent printing and approve a receipt printer for this till. Ask a manager if you cannot change these settings.') }}</li>
      </ol>
      <p v-if="notice" role="status">{{ notice }}</p>
      <p v-if="error" class="auto-print-error" role="alert">{{ error }}</p>
      <footer><button type="button" class="btn btn-outline" @click="close">{{ t('Not now') }}</button><button type="button" class="btn btn-primary" :disabled="busy" @click="connect">{{ t(busy ? 'Connecting…' : 'Connect and enable') }}</button></footer>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, ref, onBeforeUnmount } from 'vue'
import { useSessionStore } from '../stores/session'
import { printManager } from '../printing/index.js'
import { automaticReceiptEnabled, setAutomaticReceipt } from '../printing/autoReceipt.js'
import { t } from '../i18n'

defineProps({ disabled: Boolean })
const session = useSessionStore()
const titleId = 'auto-print-help-' + crypto.randomUUID()
const enabled = computed(() => automaticReceiptEnabled(session.posProfile, session.settings.esafe_printing))
const modeDescription = computed(() => t(enabled.value ? 'On: print the receipt automatically after a successful sale.' : 'Off: do not print automatically. Select Print receipt on the sale-complete screen to print manually.'))
const switchInput = ref(null), helpDialog = ref(null), busy = ref(false), error = ref(''), notice = ref('')
let generation = 0
function restoreFocus() { switchInput.value?.focus() }
function close() { generation++; helpDialog.value?.close() }
onBeforeUnmount(() => { generation++ })
async function ready(profile) {
  if (printManager.state.connection !== 'connected') { notice.value = t('ESAFE Printer Manager is disconnected or needs approval.'); return false }
  if (!session.settings.esafe_printing?.silent) { notice.value = t('Enable ESAFE silent printing in POS Printing first.'); return false }
  const binding = await printManager.binding(profile)
  if (!binding.receipt) { notice.value = t('Approve and save a receipt printer in POS Printing first.'); return false }
  return true
}
async function toggle(event) {
  const requested = event.target.checked
  event.target.checked = enabled.value
  error.value = ''; notice.value = ''
  if (!requested) {
    try { setAutomaticReceipt(session.posProfile, false) } catch (e) { session.notify(t('Could not save auto print preference: {error}', { error: e.message }), true) }
    return
  }
  const profile = session.posProfile, token = ++generation
  busy.value = true
  try {
    if (await ready(profile) && token === generation && profile === session.posProfile) setAutomaticReceipt(profile, true)
    else if (token === generation) helpDialog.value?.showModal()
  } catch (e) { error.value = e.message; if (token === generation) helpDialog.value?.showModal() }
  finally { busy.value = false }
}
async function connect() {
  const profile = session.posProfile, token = ++generation
  busy.value = true; error.value = ''; notice.value = ''
  try {
    await printManager.resume()
    await printManager.connect({ explicit: true })
    if (token !== generation || profile !== session.posProfile) return
    if (await ready(profile) && token === generation) { setAutomaticReceipt(profile, true); close() }
  } catch (e) { if (token === generation) error.value = e.message }
  finally { busy.value = false }
}
</script>

<style scoped>
.auto-receipt { display:inline-flex; align-items:center; justify-content:center; gap:7px; padding:5px 8px; min-height:36px; color:var(--text); background:var(--glass-surface); border:1px solid var(--glass-border); border-radius:10px; font-size:12px; white-space:nowrap; }
.auto-receipt svg { flex:none; }
.auto-print-help { width:min(480px,calc(100% - 24px)); max-height:calc(100dvh - 32px); padding:20px; border:1px solid var(--border); border-radius:16px; color:var(--text); background:var(--card-bg); box-shadow:var(--shadow-dialog); overflow:auto; }
.auto-print-help::backdrop { background:#0008; }
.auto-print-help header,.auto-print-help footer { display:flex; align-items:center; justify-content:space-between; gap:10px; }
.auto-print-help h2 { font-size:18px; margin:0; }
.auto-print-help p,.auto-print-help li { font-size:13px; line-height:1.6; }
.auto-print-help ol { padding-inline-start:22px; }
.auto-print-help li { margin-block:8px; }
.auto-print-error { color:var(--red); }
</style>
