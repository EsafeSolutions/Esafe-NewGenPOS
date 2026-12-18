<template>
  <section class="connectivity-status" :class="[tone, { embedded }]" :aria-label="t('POS connectivity')">
    <div class="connectivity-copy" role="status" aria-live="polite">
      <span class="connection-dot" aria-hidden="true" />
      <strong>{{ label }}</strong>
      <span class="connection-detail">{{ detail }}</span>
    </div>
    <button type="button" class="btn-ghost connection-check" :disabled="checking" :title="checkedAt ? t('Last checked: {time}', { time: new Date(checkedAt).toLocaleTimeString() }) : t('Check connection to ERPNext')" @click="check(true)">{{ checking ? t('Checking…') : t('Recheck connection') }}</button>
    <CacheStatus :embedded="embedded" />
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { call, OfflineError, serverConnection } from '../api'
import { useSessionStore } from '../stores/session'
import { t } from '../i18n'
import CacheStatus from './CacheStatus.vue'
const session = useSessionStore()
defineProps({ embedded: Boolean })
const emit = defineEmits(['status'])
const browserOnline = ref(navigator.onLine !== false), checking = ref(false), available = ref(null)
const checkedAt = ref(null), latency = ref(null), signInNeeded = ref(false)
let alive = true, timer
const label = computed(() => {
  if (!browserOnline.value) return t('Offline')
  if (checking.value) return t('Checking connection…')
  if (signInNeeded.value) return t('Check sign-in')
  if (serverConnection.reason === 'busy') return t('Server busy')
  if (serverConnection.reason === 'slow') return t('Server slow')
  if (available.value === true && session.offline) return t('Reconnect needed')
  if (available.value === false || session.offline) return t('ERPNext unavailable')
  if (available.value === null) return t('Connection not checked')
  return latency.value >= 1500 ? t('Slow connection') : t('Online')
})
const tone = computed(() => !browserOnline.value || session.offline || available.value === false ? 'disconnected' : available.value === null || checking.value || signInNeeded.value || latency.value >= 1500 ? 'checking' : 'connected')
const detail = computed(() => {
  if (!browserOnline.value) return t('No network connection')
  if (checking.value) return t('Contacting ERPNext')
  if (signInNeeded.value) return t('ERPNext could not confirm your session')
  if (serverConnection.reason === 'busy') return t('ERPNext asked this till to wait. Saved sales will retry automatically.')
  if (serverConnection.reason === 'slow') return t('ERPNext took too long to respond. Checking again automatically.')
  if (available.value === true && session.offline) return t('ERPNext responded. Recheck connection to reconnect this till.')
  if (available.value === false || session.offline) return t('Online-only sales features may be unavailable')
  if (available.value === true) return t('Connected to CLOUD · {ms} ms', { ms: latency.value })
  return t('Checking the server before confirming online status')
})
watch([tone, label], ([tone, label]) => emit('status', { tone, label }), { immediate: true })
async function check(recover = false) {
  if (checking.value || !alive) return
  browserOnline.value = navigator.onLine !== false
  if (!browserOnline.value) { available.value = false; session.markOffline(); return }
  checking.value = true
  signInNeeded.value = false
  const started = performance.now()
  try {
    const result = await call('esafepos.api.session.ping', {}, { timeout: 4000, progress: false })
    if (!alive) return
    if (!result?.ok || !result.user || result.user === 'Guest' || (session.user && result.user !== session.user)) {
      available.value = false
      signInNeeded.value = true
      return
    }
    latency.value = Math.round(performance.now() - started)
    available.value = true
    if (recover && session.offline) await session.reconnect()
  } catch (error) {
    if (!alive) return
    available.value = false
    if (error instanceof OfflineError) session.markOffline()
    else signInNeeded.value = true
  } finally {
    if (alive) { checkedAt.value = Date.now(); checking.value = false }
  }
}
function offline() {
  browserOnline.value = false
  available.value = false
  session.markOffline()
}
function online() { browserOnline.value = true; check() }
function refresh() {
  // The session's existing offline heartbeat handles automatic recovery.
  // Avoid a second retry loop or background progress popups while offline.
  if (document.visibilityState !== 'hidden' && !session.offline && (!checkedAt.value || Date.now() - checkedAt.value >= 60000)) check()
}
watch(() => session.offline, value => { if (value) available.value = false; else refresh() })
onMounted(() => {
  check()
  timer = setInterval(refresh, 60000)
  window.addEventListener('online', online)
  window.addEventListener('offline', offline)
  document.addEventListener('visibilitychange', refresh)
})
onBeforeUnmount(() => {
  alive = false
  clearInterval(timer)
  window.removeEventListener('online', online)
  window.removeEventListener('offline', offline)
  document.removeEventListener('visibilitychange', refresh)
})
</script>

<style scoped>
.connectivity-status { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 3px 12px; padding: 3px 12px; flex-shrink: 0; background: var(--surface-2); border-bottom: 1px solid var(--border); color: var(--text); font-size: 12px; line-height: 1.5; }
.connectivity-copy { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; min-width: 0; }
.connectivity-status { position: relative; }
.connection-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; background: var(--amber); }
.connected .connection-dot { background: var(--brand); }
.disconnected .connection-dot { background: var(--red); }
.connection-detail { color: var(--text-muted); }
.connection-check { padding: 4px 7px; min-height: 30px; font-size: 12px; color: var(--text); white-space: nowrap; }
.connection-check:focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
.embedded { display: grid; padding: 0; border: 0; background: transparent; gap: 8px; }
.embedded .connection-check { justify-self: start; padding-inline: 0; color: var(--brand-dark); }
@media (max-width: 540px) { .connectivity-status { padding-inline: 10px; } .connection-detail { font-size: 11px; } }
@media print { .connectivity-status { display: none !important; } }
</style>
