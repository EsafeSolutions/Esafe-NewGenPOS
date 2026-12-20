<template>
  <div class="expand-search" :class="{ expanded: open || modelValue }">
    <button type="button" class="expand-trigger" :aria-label="label" :aria-expanded="!!(open || modelValue)" @click="expand"><Icon name="search" /></button>
    <input ref="input" :value="modelValue" :tabindex="open || modelValue ? 0 : -1" :aria-label="label" :placeholder="placeholder" @input="$emit('update:modelValue', $event.target.value)" @keydown.esc="collapse" @blur="!modelValue && (open = false)" />
    <kbd v-if="open || modelValue" aria-hidden="true">/</kbd>
  </div>
</template>
<script setup>
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
import Icon from './Icon.vue'
defineProps({ modelValue: String, label: String, placeholder: String })
const emit = defineEmits(['update:modelValue'])
const open = ref(false), input = ref(null)
async function expand() { open.value = true; await nextTick(); input.value?.focus() }
function collapse() { emit('update:modelValue', ''); open.value = false; input.value?.blur() }
function shortcut(event) { if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey && !event.target.closest('input,textarea,select,[contenteditable="true"]')) { event.preventDefault(); expand() } }
onMounted(() => document.addEventListener('keydown', shortcut))
onBeforeUnmount(() => document.removeEventListener('keydown', shortcut))
</script>
<style scoped>
.expand-search { display:flex; align-items:center; position:relative; width:42px; max-width:100%; border:1px solid var(--border); border-radius:24px; background:var(--input-bg); overflow:hidden; transition:width 300ms var(--ease-spring); }
.expand-search.expanded { width:100%; }.expand-trigger { flex:none; width:40px; height:40px; display:grid; place-items:center; color:var(--brand-dark); }
.expand-search input { min-width:0; width:0; flex:1; border:0; box-shadow:none; padding:9px 0; background:transparent; opacity:0; }.expanded input { opacity:1; }
kbd { margin-inline:8px; color:var(--text-muted); }.expand-search:focus-within { outline:2px solid var(--brand); outline-offset:2px; }
@media(prefers-reduced-motion:reduce) { .expand-search { transition:none; } }
</style>
