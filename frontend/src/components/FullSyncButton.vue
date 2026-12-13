<template>
  <button v-if="!session.reportsOnly" type="button" class="lang-pill full-sync-button"
    :disabled="disabled" :title="disabled ? t('Finish the current sale or upload before syncing') : t('Send saved sales and refresh this POS')"
    @click="start">
    <Icon name="refresh" /><span>{{ t('Send & sync') }}</span>
    <span v-if="session.queuedCount" class="sync-count">{{ session.queuedCount }}</span>
  </button>
  <dialog ref="dialog" class="full-sync-dialog" role="dialog" aria-modal="true" aria-labelledby="full-sync-title"
    @cancel="busy && $event.preventDefault()">
    <div class="sync-dialog-body">
      <h2 id="full-sync-title">{{ t('Send & sync') }}</h2>
      <p class="muted">{{ t('Sends queued sales and returns, then refreshes settings, promotions, products, prices, stock and recent customers for this outlet.') }}</p>
      <ProcessingProgress v-if="busy" :label="t(stage)" />
      <p v-else-if="error" role="alert" class="sync-error">{{ error }}</p>
      <p v-else role="status">{{ result }}</p>
      <p v-if="!busy && remaining" class="muted">{{ t('Open the offline sales log to review entries that still need attention.') }}</p>
      <div class="sync-dialog-actions">
        <button v-if="!busy && remaining" type="button" class="btn btn-outline" @click="dialog.close(); emit('show-queue')">{{ t('View unsent entries') }}</button>
        <button v-if="!busy" type="button" class="btn btn-primary" @click="dialog.close()">{{ t('Close') }}</button>
      </div>
    </div>
  </dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import ProcessingProgress from './ProcessingProgress.vue'
import { useSessionStore } from '../stores/session'
import { useCatalogStore } from '../stores/catalog'
import { useCartStore } from '../stores/cart'
import { call, OfflineError } from '../api'
import { runFullSync } from '../fullSync'
import { prepareAppUpdate } from '../appUpdates'
import { readCacheStatus } from '../cacheStatus'
import { ensurePersistentStorage } from '../offline'
import { restoreOfflineShell } from '../offlineShell'
import { t } from '../i18n'

const emit = defineEmits(['show-queue'])
const session = useSessionStore(), catalog = useCatalogStore(), cart = useCartStore()
const dialog = ref(null), busy = ref(false), stage = ref(''), error = ref(''), result = ref(''), remaining = ref(0)
const disabled = computed(() => busy.value || session.syncing || session.locked || cart.submitting || cart.lines.length > 0 || Boolean(cart.exchange))

async function start() {
  if (disabled.value || document.querySelector('.pay-overlay, .modal-backdrop, dialog[open], [data-b2b-dirty="true"]')) return
  busy.value = true
  error.value = ''; result.value = ''; remaining.value = 0
  dialog.value.showModal()
  try {
    const summary = await runFullSync({ session, catalog,
      ping: () => call('esafepos.api.session.ping', {}, { progress: false }),
      prepareOffline: async () => {
        await ensurePersistentStorage()
        const status = await readCacheStatus({ profile: session.posProfile, user: session.user })
        if (status.core && status.worker) return
        if (!window.esafepos_shell_revision || !navigator.serviceWorker) throw new Error('Offline startup is not available in this browser. Use a supported browser over HTTPS.')
        await restoreOfflineShell(window.esafepos_shell_revision)
        const activate = await prepareAppUpdate(window.esafepos_shell_revision)
        if (!activate) throw new Error('Offline app files could not be prepared. Check the worker and try again.')
        // This repairs only the currently running build. A newer deployment
        // still requires Agree and update; prepareAppUpdate checks the revision.
        if (cart.lines.length || cart.submitting || session.locked || session.offline) throw new Error('Finish the current task before preparing offline files.')
        await activate()
        const complete = await readCacheStatus({ profile: session.posProfile, user: session.user })
        if (!complete.core) throw new Error('Offline app files are incomplete. Review the POS update and retry.')
      },
      onStage: value => { stage.value = value },
    })
    remaining.value = summary.remaining
    result.value = summary.remaining
      ? t('Data refreshed. {n} queued entries still need attention.', { n: summary.remaining })
      : t('Sync complete. All queued entries were sent and POS data was refreshed.')
    window.dispatchEvent(new Event('esafepos-sync-complete'))
  } catch (failure) {
    if (failure instanceof OfflineError) session.markOffline()
    error.value = t(failure.message || 'Sync could not finish. Try again.')
    await session.refreshQueueCount().catch(() => {})
    remaining.value = session.queuedCount
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.full-sync-button { display: inline-flex; align-items: center; gap: 6px; flex: none; white-space: nowrap; }
.full-sync-button:disabled { opacity: .55; cursor: not-allowed; }
.sync-count { min-width: 18px; padding: 1px 5px; border-radius: 10px; background: rgba(0, 0, 0, .2); font-variant-numeric: tabular-nums; }
.full-sync-dialog { width: min(480px, calc(100vw - 28px)); max-height: calc(100dvh - 28px); padding: 0; border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--card-bg); color: var(--text); box-shadow: var(--shadow-md); }
.full-sync-dialog::backdrop { background: rgba(16, 24, 40, .4); }
.sync-dialog-body { padding: 24px; }
h2 { margin: 0 0 12px; font-size: 20px; }
p { line-height: 1.6; }
.sync-dialog-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; margin-top: 20px; }
.sync-error { color: var(--red); }
@media (max-width: 540px) { .sync-dialog-body { padding: 18px; } }
</style>
