<template>
  <section class="item-warranty" :aria-label="t('Warranty settings')">
    <h3>{{ t('Warranty settings') }}</h3>
    <p class="muted">{{ t('Customer warranty starts with the sale or linked delivery. Supplier warranty starts when the unit is received. Existing sales keep their saved terms.') }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <form v-if="draft" @submit.prevent="save">
      <fieldset :disabled="disabled || busy || session.offline || !draft.can_edit">
        <label class="warranty-check"><input v-model="draft.has_serial_no" type="checkbox" />{{ t('Track each unit by serial number') }}</label>
        <p class="muted">{{ t('ERPNext may refuse serial-tracking changes for items with stock history. Configure tracking before receiving goods.') }}</p>
        <div class="warranty-pair"><label>{{ t('Customer warranty days') }}<input v-model.number="draft.warranty_days" type="number" min="0" max="36500" step="1" required /></label><label>{{ t('Supplier warranty days') }}<input v-model.number="draft.supplier_warranty_days" type="number" min="0" max="36500" step="1" required /></label></div>
        <label>{{ t('Warranty terms') }}<textarea v-model="draft.terms" rows="3" maxlength="5000" /></label>
        <button class="btn btn-primary">{{ busy ? t('Saving…') : t('Save warranty settings') }}</button>
      </fieldset>
    </form>
  </section>
</template>

<script setup>
import { ref, watch } from 'vue'
import { call } from '../api'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const props = defineProps({ itemCode: String, disabled: Boolean })
const emit = defineEmits(['busy', 'saved'])
const session = useSessionStore(), draft = ref(null), error = ref(''), busy = ref(false)
let generation = 0
watch(() => [props.itemCode, session.posProfile, session.offline], async () => {
  const token = ++generation
  draft.value = null; error.value = ''
  if (!props.itemCode || session.offline) return
  try {
    const result = await call('esafepos.api.warranties.item_settings', { pos_profile: session.posProfile, item_code: props.itemCode })
    if (token === generation) draft.value = result
  } catch (e) { if (token === generation) error.value = e.message }
}, { immediate: true })
async function save() {
  if (busy.value || props.disabled || session.offline) return
  const token = generation
  busy.value = true; emit('busy', true); error.value = ''
  try {
    const result = await call('esafepos.api.warranties.save_item_settings', { pos_profile: session.posProfile, item_code: props.itemCode,
      warranty_days: draft.value.warranty_days, supplier_warranty_days: draft.value.supplier_warranty_days,
      terms: draft.value.terms, has_serial_no: draft.value.has_serial_no ? 1 : 0 })
    if (token === generation) { draft.value = result; emit('saved', result); session.notify(t('Warranty settings saved')) }
  } catch (e) { if (token === generation) error.value = e.message }
  finally { busy.value = false; emit('busy', false) }
}
</script>

<style scoped>
.item-warranty { border-top: 1px solid var(--border); padding-top: 18px; display: grid; gap: 12px; }
h3, p { margin: 0; }
fieldset { border: 0; padding: 0; margin: 0; display: grid; gap: 14px; min-width: 0; }
label { display: grid; gap: 6px; }
.warranty-check { display: flex; align-items: center; gap: 8px; }
.warranty-check input { width: auto; }
.warranty-pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
input, textarea { max-width: 100%; }
button { justify-self: start; }
@media (max-width: 700px) { .warranty-pair { grid-template-columns: minmax(0, 1fr); } }
</style>
