<template>
  <details ref="root" class="connection-menu" @keydown.esc.stop.prevent="close(true)">
    <summary ref="trigger" :class="[status.tone, { disconnected: session.offline }]" :title="status.label" :aria-label="t('Connection, cache & sync')">
      <span class="status-dot" aria-hidden="true" />
      <span>{{ t(session.offline ? serverConnection.reason === 'busy' ? 'Server busy' : serverConnection.reason === 'slow' ? 'Server slow' : 'Offline' : 'Connection') }}</span>
      <b v-if="session.queuedCount" class="queue-count">{{ session.queuedCount > 99 ? '99+' : session.queuedCount }}</b>
      <Icon v-if="updates?.revision?.value" name="refresh" :size="12" :title="t('POS update available')" />
    </summary>
    <section class="connection-panel" :aria-label="t('Connection, cache & sync')">
      <header><h2>{{ t('Connection, cache & sync') }}</h2><button class="btn btn-icon" :aria-label="t('Close connection menu')" @click="close(true)"><Icon name="close" /></button></header>
      <ConnectivityStatus embedded @status="status = $event" />
      <div class="sync-actions">
        <FullSyncButton @show-queue="emit('show-queue')" />
        <button v-if="!session.reportsOnly" class="btn btn-outline" @click="close(); emit('show-queue')">{{ t('Offline sales log') }} <b>{{ session.queuedCount }}</b></button>
      </div>
      <p class="muted small">{{ t('Connect and run Send & sync before working offline. Saved sales upload when the server returns. Keep this browser’s site data until all sales are sent.') }}</p>
      <slot />
    </section>
  </details>
</template>

<script setup>
import { inject, onBeforeUnmount, onMounted, ref } from 'vue'
import { useSessionStore } from '../stores/session'
import { t } from '../i18n'
import Icon from './Icon.vue'
import ConnectivityStatus from './ConnectivityStatus.vue'
import FullSyncButton from './FullSyncButton.vue'
import { serverConnection } from '../api'
const emit = defineEmits(['show-queue'])
const session = useSessionStore(), root = ref(null), trigger = ref(null)
const status = ref({ tone: 'checking', label: t('Connection not checked') })
const updates = inject('posUpdates', null)
function close(focus = false) { root.value?.removeAttribute('open'); if (focus) trigger.value?.focus() }
function outside(event) { if (!root.value?.contains(event.target) && !event.target.closest('dialog')) close() }
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
</script>

<style scoped>
.connection-menu { position: relative; flex: none; }
summary { display: flex; align-items: center; gap: 7px; min-height: 34px; padding: 5px 10px; border-radius: 8px; background: rgba(255,255,255,.16); color: #fff; font-size: 12px; font-weight: 700; cursor: pointer; list-style: none; white-space: nowrap; }
summary::-webkit-details-marker { display: none; }
summary:focus-visible { outline: 2px solid var(--brand-soft); outline-offset: 2px; }
.status-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--amber); }
.connected .status-dot { background: var(--brand-soft); }
.disconnected .status-dot { background: var(--amber); }
.queue-count { border-radius: 8px; padding: 1px 5px; background: rgba(0,0,0,.2); }
.connection-panel { position: absolute; top: calc(100% + 9px); inset-inline-end: 0; width: min(460px, calc(100vw - 24px)); max-height: calc(100dvh - 76px); overflow: auto; z-index: 40; padding: 18px; background: var(--card-bg); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: var(--shadow-md); }
header { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
h2 { font-size: 16px; margin: 0; }
.sync-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 16px; }
.sync-actions :deep(.full-sync-button) { color: var(--text); background: var(--surface-2); padding: 9px 12px; border-radius: var(--radius); }
p { line-height: 1.6; margin-bottom: 0; }
@media(max-width:700px) { .connection-panel { position: fixed; top: 58px; inset-inline: 12px; width: auto; } }
</style>
