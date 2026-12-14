<template>
  <div class="batch-picker">
    <label :for="id">{{ t('Stock batch') }}</label>
    <select :id="id" :value="modelValue || ''" :disabled="busy || session.offline" @change="$emit('update:modelValue', $event.target.value)">
      <option value="">{{ t('Select a batch') }}</option>
      <option v-for="batch in batches" :key="batch.name" :value="batch.name">{{ batch.name }} · {{ batch.qty }} · {{ batch.expiry_date || t('No expiry') }}</option>
    </select>
    <button type="button" class="btn btn-outline" :disabled="busy || session.offline" @click="load">{{ t('Refresh batches') }}</button>
    <small v-if="error" role="alert">{{ error }}</small>
    <small v-else>{{ t('Earliest valid expiry is suggested. Confirm the batch matches the goods being sold. Quantity must fit the selected batch.') }}</small>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { call } from '../api'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const props = defineProps({ itemCode: String, modelValue: String, id: String })
const emit = defineEmits(['update:modelValue'])
const session = useSessionStore()
const batches = ref([]), busy = ref(false), error = ref('')
let generation = 0
async function load() {
  const token = ++generation
  batches.value = []; error.value = ''
  if (session.offline) { busy.value = false; error.value = t('Batch stock requires a connection.'); return }
  busy.value = true
  try {
    const result = await call('esafepos.api.expiry.sale_batches', { pos_profile: session.posProfile, item_code: props.itemCode })
    if (token !== generation) return
    batches.value = result
    if (!props.modelValue) emit('update:modelValue', result[0]?.name || '')
    else if (!result.some(batch => batch.name === props.modelValue)) emit('update:modelValue', '')
    if (!result.length) error.value = t('No valid batch stock is available.')
  } catch (e) { if (token === generation) error.value = e.message }
  finally { if (token === generation) busy.value = false }
}
watch(() => [props.itemCode, session.posProfile, session.offline], load, { immediate: true })
</script>

<style scoped>
.batch-picker { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 12px; }
select { flex: 1; min-width: 140px; max-width: 100%; }
small { flex-basis: 100%; color: var(--text-muted); }
</style>
