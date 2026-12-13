<template>
  <dialog ref="dialog" class="shortcuts-dialog" aria-labelledby="sales-keys-title" @close="$emit('close')">
    <header><h2 id="sales-keys-title">{{ t('Sales keyboard shortcuts') }}</h2><button class="btn btn-icon" :aria-label="t('Close shortcuts')" @click="dialog.close()"><Icon name="close" /></button></header>
    <dl><template v-for="[key, label] in salesShortcuts" :key="key"><dt><kbd>{{ key }}</kbd></dt><dd>{{ t(label) }}</dd></template></dl>
    <p class="muted small">{{ t('Payment buttons show their own keys: F2 amount, F3 customer, F4 add payment, F5 method, F6 count cash, F7 display, F8 options, F9 required reference, and F10 complete.') }}</p>
    <p class="muted small">{{ t('Use Tab to move between controls and Enter to activate them. Shortcuts follow the same permissions as the buttons. On some keyboards, hold Fn with the function key.') }}</p>
  </dialog>
</template>
<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { salesShortcuts } from '../salesShortcuts'
import { t } from '../i18n'
import Icon from './Icon.vue'
defineEmits(['close'])
const dialog = ref(null)
onMounted(() => dialog.value.showModal())
onBeforeUnmount(() => dialog.value?.close())
</script>
<style scoped>
.shortcuts-dialog { width: min(430px, calc(100vw - 24px)); max-height: calc(100dvh - 24px); padding: 22px; background: var(--card-bg); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: var(--shadow-md); }
.shortcuts-dialog::backdrop { background: rgba(16,24,40,.4); }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; } h2 { font-size: 18px; margin: 0; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 14px 18px; margin-block: 24px; } dd { margin: 0; } kbd { padding: 3px 7px; border: 1px solid var(--border); border-radius: 4px; background: var(--surface-2); }
p { line-height: 1.6; }
</style>
