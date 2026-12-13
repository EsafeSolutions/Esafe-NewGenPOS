<template>
  <details class="cache-status" :class="{ embedded }">
    <summary><span class="cache-dot" :class="{ good: complete && !updatePending }" aria-hidden="true" />{{ label }}</summary>
    <section class="cache-panel" :aria-label="t('POS cache details')">
      <strong>{{ t('POS cache checker') }}</strong>
      <ProcessingProgress v-if="busy" :label="t('Checking saved data…')" />
      <dl v-if="snapshot">
        <dt>{{ t('Core app files') }}</dt><dd>{{ t(snapshot.core ? 'Saved for this app revision' : 'Not fully cached or unavailable') }}</dd>
        <dt>{{ t('Required app files') }}</dt><dd>{{ snapshot.cachedAssets }} / {{ snapshot.assets }}</dd>
        <dt>{{ t('Offline worker') }}</dt><dd>{{ t(snapshot.worker ? 'Controlling this till' : 'Not controlling this page yet') }}</dd>
        <dt>{{ t('Till settings') }}</dt><dd>{{ t(snapshot.bootstrap ? 'Saved for this user and outlet' : 'No matching saved settings') }}</dd>
        <dt>{{ t('Products') }}</dt><dd>{{ snapshot.products }} · {{ t(snapshot.catalogScope ? 'Current user and outlet verified' : 'Outlet or cache scope not verified') }}</dd>
        <dt>{{ t('Last full product cache') }}</dt><dd>{{ snapshot.savedAt ? new Date(snapshot.savedAt).toLocaleString() : t('Not recorded') }}</dd>
        <dt>{{ t('Storage persistence') }}</dt><dd>{{ t(snapshot.persistent === true ? 'Protected from automatic eviction' : snapshot.persistent === false ? 'Browser may remove saved data' : 'Not available') }}</dd>
        <dt>{{ t('POS update') }}</dt><dd>{{ t(updatePending ? 'Update available — review the update notice' : 'No update currently detected') }}</dd>
      </dl>
      <p v-if="snapshot?.error" role="alert">{{ t('Some cache checks could not be completed.') }}</p>
      <p>{{ t('Standard sales use saved products, customers, prices and promotions while offline. Keep an open shift on this device. Live balances, approvals, serial numbers and server-only documents still need a connection.') }}</p>
      <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="check">{{ t('Recheck cache') }}</button>
    </section>
  </details>
</template>

<script setup>
import ProcessingProgress from '../components/ProcessingProgress.vue'
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSessionStore } from '../stores/session'
import { readCacheStatus } from '../cacheStatus'
import { t } from '../i18n'
const session = useSessionStore(), updates = inject('posUpdates', null)
defineProps({ embedded: Boolean })
const snapshot = ref(null), busy = ref(false)
let alive = true, generation = 0, timer
const updatePending = computed(() => Boolean(updates?.revision?.value))
const complete = computed(() => snapshot.value && !snapshot.value.error && snapshot.value.worker && snapshot.value.core && snapshot.value.bootstrap && snapshot.value.catalogScope)
const label = computed(() => t(busy.value ? 'Cache: checking…' : updatePending.value ? 'Cache: update available' : complete.value ? 'Cache: saved' : 'Cache: needs checking'))
async function check() {
  if (busy.value) return
  busy.value = true
  const current = ++generation
  const profile = session.posProfile, user = session.user
  try {
    const result = await readCacheStatus({ profile, user })
    if (alive && current === generation && profile === session.posProfile && user === session.user) snapshot.value = result
  } catch { if (alive && current === generation) snapshot.value = { error: true, products: 0 } }
  finally {
    if (alive) {
      busy.value = false
      if (profile !== session.posProfile || user !== session.user) check()
    }
  }
}
function visibleCheck() { if (!document.hidden) check() }
watch(() => [session.user, session.posProfile], () => { generation++; snapshot.value = null; if (!busy.value) check() })
onMounted(() => { check(); timer = setInterval(visibleCheck, 60000); document.addEventListener('visibilitychange', visibleCheck); window.addEventListener('esafepos-sync-complete', visibleCheck) })
onBeforeUnmount(() => { alive = false; generation++; clearInterval(timer); document.removeEventListener('visibilitychange', visibleCheck); window.removeEventListener('esafepos-sync-complete', visibleCheck) })
</script>

<style scoped>
.cache-status { font-size: 12px; min-width: 0; }
summary { display: flex; gap: 6px; align-items: center; cursor: pointer; padding: 5px 0; list-style: none; }
summary::-webkit-details-marker { display: none; }
.cache-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--amber); flex-shrink: 0; }
.cache-dot.good { background: var(--brand); }
.cache-panel { position: absolute; z-index: 2601; inset-inline-end: 12px; top: 100%; width: min(440px, calc(100vw - 24px)); max-height: 65dvh; overflow: auto; padding: 16px; background: var(--card-bg); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius); box-shadow: var(--shadow-md); }
.embedded .cache-panel { position: static; width: auto; max-height: none; padding: 10px 0; border: 0; border-top: 1px solid var(--border); border-radius: 0; box-shadow: none; }
.embedded > summary::after { content: '›'; margin-inline-start: auto; font-size: 18px; }
.embedded[open] > summary::after { transform: rotate(90deg); }
dl { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 8px 12px; } dt { color: var(--text-muted); } dd { margin: 0; overflow-wrap: anywhere; }
p { color: var(--text-muted); line-height: 1.5; }
summary:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
@media (max-width: 540px) { dl { grid-template-columns: 1fr; } dd { margin-bottom: 5px; } }
@media print { .cache-status { display: none !important; } }
</style>
