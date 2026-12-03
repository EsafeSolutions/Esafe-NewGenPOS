<template>
  <section class="device-settings" :aria-label="t('Saved device settings')">
    <h3>{{ t('Saved device settings') }}</h3>
    <p role="status">{{ state.ready ? t('This device: {name}', { name: state.label }) : t('Device backup is not connected.') }}
      {{ state.pending ? t('Local changes are waiting to sync.') : state.ready ? t('Saved settings restore automatically when this device reconnects.') : '' }}</p>
    <p v-if="state.ready">{{ t('Device ID') }}: <code>{{ state.deviceId?.slice(0, 12) }}</code></p>
    <p>{{ t('Printer and drawer choices belong to this device and outlet. The same user and shift on another device keeps separate choices.') }}</p>
    <p v-if="state.error" class="device-error" role="alert">{{ state.error }}</p>
    <button class="btn btn-outline btn-sm" :disabled="busy || session.offline" @click="retry">{{ t('Sync device settings') }}</button>
    <details v-if="session.permissions.settings" class="device-recovery">
      <summary>{{ t('Device name and recovery') }}</summary>
      <p>{{ t('Keep a recovery code outside this browser. If all browser data is cleared, use it to reconnect this device to its saved settings. Generating a new code replaces the previous code.') }}</p>
      <p>{{ t('Recovery transfers an existing device profile. Set up a second device separately; do not reuse the first device’s recovery code. After recovery, approve local printers and configure the local drawer again.') }}</p>
      <form class="device-form" @submit.prevent="generate">
        <label><span>{{ t('Device name') }}</span><input v-model="label" maxlength="100" required :disabled="busy" /></label>
        <button class="btn btn-outline" :disabled="busy || session.offline">{{ t('Generate recovery code') }}</button>
      </form>
      <p v-if="generated" class="device-code" role="status">{{ t('Save this code now. It is shown only here:') }} <code>{{ generated }}</code></p>
      <form class="device-form" @submit.prevent="recover">
        <label><span>{{ t('Saved recovery code') }}</span><input v-model="code" autocomplete="off" spellcheck="false" maxlength="36" required :disabled="busy" /></label>
        <button class="btn btn-outline" :disabled="busy || session.offline || !safeToRecover">{{ t('Restore saved device') }}</button>
      </form>
      <p v-if="!safeToRecover">{{ t('Finish the sale, sync queued sales and resolve active print jobs before restoring another device identity.') }}</p>
      <p>{{ t('Recovery reconnects this browser and disconnects the previous device identity. Printer approval, pop-up permission and local advert files may need setup again.') }}</p>
    </details>
    <p v-if="notice" role="status">{{ notice }}</p><p v-if="error" class="device-error" role="alert">{{ error }}</p>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { useSessionStore } from '../stores/session'
import { useCartStore } from '../stores/cart'
import { t } from '../i18n'
import { deviceSettingsState as state, initializeDeviceSettings, restoreDeviceSettings, createDeviceRecoveryCode, recoverDeviceSettings } from '../deviceSettings'
import { selectDisplayProfile } from '../customerDisplay'
import { printManager } from '../printing/index.js'
const props = defineProps({ profile: String })
const emit = defineEmits(['restored'])
const session = useSessionStore(), cart = useCartStore()
const busy = ref(false), label = ref(state.label || 'POS device'), code = ref(''), generated = ref(''), error = ref(''), notice = ref('')
const activeProfile = computed(() => props.profile || session.posProfile)
const safeToRecover = computed(() => !cart.lines.length && !cart.submitting && !session.syncing && !session.queuedCount &&
  !printManager.state.busy && !['connecting', 'approving'].includes(printManager.state.connection) &&
  !printManager.state.jobs.some(job => !['completed', 'failed', 'cancelled'].includes(job.state)))
watch(() => state.label, value => { if (value) label.value = value })
async function run(action) { busy.value = true; error.value = ''; notice.value = ''; try { await action() } catch (e) { error.value = e.message } finally { busy.value = false } }
function retry() { return run(async () => {
  if (!await initializeDeviceSettings()) throw new Error(state.error)
  await restoreDeviceSettings(activeProfile.value)
  if (activeProfile.value === session.posProfile) selectDisplayProfile(session.posProfile)
  printManager.state.bindingRevision++
  emit('restored')
}) }
function generate() { return run(async () => { generated.value = await createDeviceRecoveryCode(label.value) }) }
function recover() { if (!safeToRecover.value) return; return run(async () => {
  await recoverDeviceSettings(code.value, activeProfile.value)
  printManager.disconnect()
  printManager.state.printGrants = []; printManager.state.bindingRevision++
  if (activeProfile.value === session.posProfile) selectDisplayProfile(session.posProfile)
  code.value = ''; generated.value = ''
  notice.value = t('Device restored. Generate a new recovery code, approve this device’s printers and configure its cash drawer.')
  emit('restored')
}) }
</script>
<style scoped>
.device-settings{border-top:1px solid var(--border);padding:20px 0}.device-settings h3{font-size:14px;margin:0}.device-settings p{font-size:12px;line-height:1.7;color:var(--text-muted);margin:10px 0}.device-recovery{margin-top:16px}.device-recovery summary{font-size:13px;font-weight:600;cursor:pointer}.device-form{display:flex;align-items:end;gap:12px;margin:16px 0}.device-form label{display:grid;gap:7px;flex:1;min-width:0;font-size:12px}.device-form input{width:100%;box-sizing:border-box;padding:10px;border:1px solid var(--border);border-radius:var(--radius);background:var(--input-bg);color:var(--text);font:inherit}.device-code code{display:block;overflow-wrap:anywhere;user-select:all;color:var(--text)}.device-settings .device-error{color:var(--red)}button:focus-visible,summary:focus-visible{outline:2px solid var(--brand);outline-offset:3px}
@media(max-width:600px){.device-form{flex-direction:column;align-items:stretch}.device-form .btn{width:100%}}
</style>
