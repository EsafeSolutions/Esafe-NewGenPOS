<template>
  <section class="price-policy" :aria-label="t(priceUpdates ? 'Automatic item price updates' : allowBelowCost ? 'Allow selling below valuation and buying rate' : 'Selling price validation')">
    <h3>{{ t(priceUpdates ? 'Automatic item price updates' : allowBelowCost ? 'Allow selling below valuation and buying rate' : 'Validate selling price against cost') }}</h3>
    <p>{{ t(priceUpdates ? 'ERPNext setting for all companies and outlets. Off: keep existing Item Price rates when transaction rates change. On: allow ERPNext to overwrite existing prices from transaction rates.' : allowBelowCost ? 'ERPNext uses one shared rule for both valuation and last buying rate checks. On: allow selling below either cost. Off: enforce the purchase and valuation minimums. This changes Selling Settings for all companies and outlets, including shift posting; it does not change item costs or selling prices.' : 'ERPNext setting for all companies and outlets. On: reject selling prices below purchase or valuation cost. Off: allow selling below cost.') }}</p>
    <ProcessingProgress v-if="loading" :label="t('Loading…')" />
    <template v-else-if="config">
      <label class="policy-choice">
        <input type="checkbox" v-model="choice" :disabled="busy || !config.can_write || session.offline" />
        <span>{{ t(priceUpdates ? 'Update existing Price List Rate' : allowBelowCost ? 'Allow selling below valuation and last buying rate' : 'Validate selling price for Item against purchase or valuation rate') }} — {{ choice ? t('On') : t('Off') }}</span>
      </label>
      <button class="btn btn-outline btn-sm" :disabled="busy || !config.can_write || session.offline || Number(enabled) === Number(config.enabled)" @click="save">
        {{ busy ? t('Saving…') : t(priceUpdates ? 'Save price update setting' : allowBelowCost ? 'Save selling rule' : 'Save validation setting') }}
      </button>
      <span v-if="saved" class="muted" role="status">{{ t('Saved') }}</span>
      <p v-if="!config.can_write" class="muted">{{ t(priceUpdates ? 'Changing this setting requires ERPNext Stock Settings write access.' : 'Changing this setting requires ERPNext Selling Settings write access.') }}</p>
      <p v-if="priceUpdates" class="muted">{{ t('Recommended: Off, so a discounted sale does not replace the standing selling price. Manual price edits still work.') }}</p>
      <p v-if="priceUpdates && config.auto_insert_enabled" class="muted">{{ t('Auto insert Item Price if missing is still on in Stock Settings. Missing prices may still be created; this switch controls updates to existing prices.') }}</p>
    </template>
    <p v-if="error" class="policy-error" role="alert">{{ error }} <button class="btn btn-ghost btn-sm" :disabled="busy" @click="load">{{ t('Refresh') }}</button></p>
  </section>
</template>

<script setup>
import ProcessingProgress from '../components/ProcessingProgress.vue'
import { computed, ref, onMounted } from 'vue'
import { call } from '../api'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const props = defineProps({ kind: { type: String, default: 'validation' } })
const priceUpdates = computed(() => props.kind === 'price-updates')
const allowBelowCost = computed(() => props.kind === 'allow-below-cost')
const emit = defineEmits(['saved'])
const session = useSessionStore()
const config = ref(null), enabled = ref(false), loading = ref(true), busy = ref(false), error = ref(''), saved = ref(false)
const choice = computed({
  get: () => allowBelowCost.value ? !enabled.value : enabled.value,
  set: value => { enabled.value = allowBelowCost.value ? !value : value; saved.value = false },
})
async function load() {
  loading.value = true
  error.value = ''
  try {
    config.value = await call(priceUpdates.value ? 'esafepos.api.closing_repairs.price_update_policy' : 'esafepos.api.closing_repairs.selling_price_policy')
    enabled.value = Boolean(config.value.enabled)
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}
async function save() {
  if (busy.value || session.offline) return
  busy.value = true
  error.value = ''
  saved.value = false
  try {
    config.value = await call(priceUpdates.value ? 'esafepos.api.closing_repairs.set_price_update_policy' : 'esafepos.api.closing_repairs.set_selling_price_policy', { enabled: Number(enabled.value), expected: Number(config.value.enabled) })
    enabled.value = Boolean(config.value.enabled)
    saved.value = true
    emit('saved')
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
onMounted(load)
</script>

<style scoped>
.price-policy { display: grid; gap: 10px; }
h3, p { margin: 0; }
h3 { font-size: 15px; }
p { line-height: 1.5; }
.policy-choice { display: flex; align-items: flex-start; gap: 9px; }
input { flex: none; margin-top: 4px; }
button { justify-self: start; }
.policy-error { color: var(--red); }
</style>
