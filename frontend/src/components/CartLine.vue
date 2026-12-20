<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <div ref="lineCard" class="line" :class="{ 'line-adjusting': pricingOpen }" tabindex="0" :aria-expanded="pricingOpen" @click="openFromCard" @keydown.enter.self="openPricing()" @keydown.space.self.prevent="openPricing()" @keydown.esc.stop="closePricing">
    <div class="line-main">
      <DisplayProductIcon :item="line" class="line-thumbnail" />
      <div class="line-info">
        <div class="line-name">{{ line.item_name }}</div>
        <div class="line-code muted">
          {{ line.item_code }}<template v-if="line.barcode"> · <Icon name="barcode" /> {{ line.barcode }}</template>
        </div>
        <button type="button" class="line-pricing" :aria-expanded="pricingOpen" :aria-label="t('Edit pricing for {item}', { item: line.item_name })" @click="openPricing('price')">{{ cart.show(line.price) }} {{ t('each') }} <Icon name="settings" :size="12" /></button>
        <button type="button" class="line-discount-action" :aria-expanded="pricingOpen && activeAdjustment === 'discount'" :aria-label="t('Discount for {item}', { item: line.item_name })" @click="openPricing('discount')"><Icon name="tag" :size="12" />{{ t('Discount') }}</button>
        <div v-if="line.warranty_days" class="line-warranty"><Icon name="shield" /> {{ warrantyLabel(line.warranty_days) }}</div>
        <div v-if="line.bundle_key" class="bundle-chip-row">
          <span class="bundle-chip"><Icon name="gift" /> {{ line.bundle_title }} × {{ line.bundle_qty || 1 }}</span>
        </div>
        <div v-if="line.bundle_discount_method === 'amount' && line.bundle_discount_amount" class="muted small">
          {{ t('{amount} discount per bundle', { amount: money(line.bundle_discount_amount, cart.saleCurrency.currency) }) }}
        </div>
        <div v-else-if="line.bundle_discount_percent" class="muted small">
          {{ t('{percent}% bundle discount', { percent: line.bundle_discount_percent }) }}
        </div>
        <div v-if="line.has_serial_no" class="serial-chips">
          <span v-for="serial in line.serial_nos" :key="serial" class="serial-chip">
            {{ serial }}
            <button class="chip-x" @click.stop="cart.removeSerial(index, serial)"><Icon name="close" /></button>
          </span>
        </div>
        <div v-if="promoTitles.length" class="line-promos">
          <span v-for="title in promoTitles" :key="title" class="promo-badge"><Icon name="star" /> {{ title }}</span>
        </div>
        <div v-if="line.manual_discount_method === 'amount' && line.manual_discount_amount" class="muted small">
          {{ t('{amount} discount per unit', { amount: money(line.manual_discount_amount, cart.saleCurrency.currency) }) }}
        </div>
        <div v-else-if="line.manual_discount_percent" class="muted small">
          {{ t('{percent}% manual discount', { percent: line.manual_discount_percent }) }}
        </div>
        <div v-if="line.price_override != null" class="muted small">
          {{ t('Price changed at the till') }}
        </div>
        <div v-if="suggestions.length" class="line-suggestions">
          <button
            v-for="(suggestion, i) in suggestions"
            :key="i"
            class="line-suggestion"
            :title="suggestion.title"
            @click.stop="$emit('suggestion', suggestion)"
          >
            <Icon name="bulb" /> {{ suggestion.message }}
          </button>
        </div>
      </div>
      <div class="line-quantity" :aria-label="t('Quantity')">
        <span v-if="line.bundle_key && !isBundleLead" class="component-quantity" :title="t('Edit quantity on the first item in this bundle.')">×{{ line.qty }}</span>
        <div v-else-if="line.bundle_key" class="inline-stepper">
          <button type="button" :aria-label="t('Decrease bundle quantity')" @click="setBundleQuantity((line.bundle_qty || 1) - 1)">−</button>
          <input type="number" min="0" step="1" inputmode="numeric" :aria-label="t('Bundle quantity for {item}', { item: line.item_name })" :value="line.bundle_qty || 1" @change="changeBundleQuantity" />
          <button type="button" :aria-label="t('Increase bundle quantity')" @click="setBundleQuantity((line.bundle_qty || 1) + 1)">+</button>
        </div>
        <div v-else class="inline-stepper" :class="{ 'serial-stepper': line.has_serial_no }">
          <button v-if="!line.has_serial_no" type="button" :aria-label="t('Decrease quantity for {item}', { item: line.item_name })" @click="cart.setQty(index, line.qty - 1)">−</button>
          <input type="number" min="0" :step="line.whole_qty ? 1 : 'any'" inputmode="decimal" :aria-label="t('Quantity for {item}', { item: line.item_name })" :value="line.qty" :disabled="Boolean(line.has_serial_no)" :title="line.has_serial_no ? t('Quantity follows scanned serials') : undefined" @change="changeQuantity" />
          <button type="button" :aria-label="t(line.has_serial_no ? 'Scan serial for {item}' : 'Increase quantity for {item}', { item: line.item_name })" @click="line.has_serial_no ? serialOpen = true : cart.setQty(index, line.qty + 1)">+</button>
        </div>
      </div>
      <button type="button" class="line-amount" :aria-label="t('Edit line amount for {item}', { item: line.item_name })" @click="openPricing('amount')">
        <div :class="{ struck: totalDiscount > 0 }">{{ cart.show(line.price * line.qty) }}</div>
        <div v-if="totalDiscount > 0" class="discounted" :class="{ 'bundle-color': line.bundle_key }">
          {{ cart.show(line.price * line.qty - totalDiscount) }}
        </div>
      </button>
      <button type="button" class="line-remove" :aria-label="t(line.bundle_key ? 'Remove bundle {item}' : 'Remove {item}', { item: line.bundle_title || line.item_name })" @click="cart.removeLine(index)"><Icon name="trash" :size="16" /></button>
    </div>

    <Teleport to="body"><Transition name="line-drawer" @after-enter="revealAdjustment" @before-leave="el => el.inert = true">
      <div v-if="pricingOpen" ref="drawer" class="line-adjust-shell line-editor-drawer" :style="drawerStyle" role="dialog" :aria-label="t('Adjust {item}', {item:line.item_name})" @keydown.esc.stop.prevent="closePricing">
        <div class="line-adjust-body" :class="'adjust-' + activeAdjustment">
          <div class="adjustment-heading"><strong>{{ t('Adjust item') }}</strong><button type="button" class="btn btn-ghost" @click="closePricing">{{ t('Done') }}</button></div>
    <BatchPicker data-adjust="batch" v-if="line.has_batch_no" :id="'line-batch-' + index" :item-code="line.item_code" :model-value="line.batch_no" @update:model-value="cart.lines[index].batch_no = $event" />
    <div v-if="line.bundle_key" class="line-edit">
      <template v-if="isBundleLead">
        <div class="edit-field discount-field" data-adjust="discount">
          <label :for="`bundle-discount-${index}`">{{ bundleDiscountMethod === 'amount' ? t('Discount per bundle') : t('Bundle discount') }}</label>
          <div class="discount-control">
            <select :aria-label="t('Bundle discount method')" :value="bundleDiscountMethod" :disabled="!canEditPrice"
              @change="cart.setBundleDiscount(line.bundle_key, 0, $event.target.value)">
              <option value="percent">%</option>
              <option value="amount">{{ t('Direct') }}</option>
            </select>
            <input :id="`bundle-discount-${index}`" type="number" min="0" step="0.01" inputmode="decimal"
              :max="bundleDiscountMethod === 'percent' ? 100 : undefined" :disabled="!canEditPrice"
              :value="bundleDiscountMethod === 'amount' ? (line.bundle_discount_amount || 0) : (line.bundle_discount_percent || 0)"
              @input="cart.setBundleDiscount(line.bundle_key, $event.target.value)" />
            <span v-if="bundleDiscountMethod === 'amount'" class="muted small">{{ cart.saleCurrency.currency }}</span>
          </div>
        </div>
        <span class="bundle-hint muted small">{{ t('Quantity and discount apply to the complete bundle.') }}</span>
      </template>
      <span v-else class="muted small">{{ t('Edit quantity and discount on the first item in this bundle.') }}</span>
    </div>
    <div v-else class="line-edit">
      <QuantityAmountField data-adjust="amount" v-if="!line.has_serial_no" :id="`line-amount-${index}`" compact
        :quantity="line.qty" :unit-price="amountRate" :currency="cart.saleCurrency.currency"
        :unit="line.selling_uom || line.uom" :whole-quantity="Boolean(line.whole_qty)"
        :disabled="cart._pricePending && line.price_override == null"
        @update:quantity="cart.setQty(index, $event)" />
      <!-- A price typed for this line: the outlet allows it (POS Profile, Allow
           User to Edit Rate) and the person may edit prices. -->
      <div class="edit-field" data-adjust="price">
        <label :for="`line-price-${index}`">{{ t('Unit price') }} ({{ cart.saleCurrency.currency }})</label>
        <input
          :id="`line-price-${index}`"
          type="number"
          min="0"
          step="0.01"
          inputmode="decimal"
          class="price-in"
          :disabled="!canChangePrice"
          :title="canChangePrice ? '' : priceHint"
          :value="priceText"
          :placeholder="String(listPrice)"
          @change="setPrice($event)"
          @keydown.enter="$event.target.blur()"
        />
        <button v-if="canChangePrice && line.price_override != null" class="reset-price" @click="resetPrice">{{ t('Reset price') }}</button>
      </div>
      <div class="edit-field discount-field">
        <label :for="`line-discount-${index}`">{{ discountMethod === 'amount' ? t('Discount per unit') : t('Discount') }}</label>
        <div class="discount-control">
        <select :aria-label="t('Item discount method')" :value="discountMethod" :disabled="!canEditPrice" @change="cart.setLineDiscount(index, 0, $event.target.value)">
          <option value="percent">%</option>
          <option value="amount">{{ t('Direct') }}</option>
        </select>
        <input
          :id="`line-discount-${index}`"
          type="number"
          min="0"
          :max="discountMethod === 'percent' ? 100 : undefined"
          step="0.01"
          inputmode="decimal"
          :value="discountMethod === 'amount' ? (line.manual_discount_amount || 0) : (line.manual_discount_percent || 0)"
          :disabled="!canEditPrice"
          :title="canEditPrice ? '' : t('You are not allowed to edit prices')"
          @input="setDiscount($event.target.value)"
          @change="setDiscount($event.target.value)"
        />
        <span v-if="discountMethod === 'amount'" class="muted small">{{ cart.saleCurrency.currency }}</span>
        </div>
      </div>
      <div v-if="!canChangePrice" class="price-hint muted small">{{ priceHint }}</div>
    </div>

        </div>
      </div>
    </Transition></Teleport>
    <Teleport to="body"><SerialModal
      v-if="serialOpen"
      :item="line"
      @close="serialOpen = false"
      @add="onSerialAdded"
    /></Teleport>
  </div>
</template>

<script setup>
import BatchPicker from './BatchPicker.vue'
import Icon from './Icon.vue'
import DisplayProductIcon from './DisplayProductIcon.vue'
import QuantityAmountField from './QuantityAmountField.vue'
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { t } from '../i18n'
import { useCartStore } from '../stores/cart'
import { useSessionStore } from '../stores/session'
import { money, warrantyLabel } from '../format'
import SerialModal from './SerialModal.vue'

import { computed } from 'vue'

const session = useSessionStore()
const canEditPrice = computed(() => session.permissions?.can_edit_price !== false)
const canChangePrice = computed(() => Boolean(session.permissions?.can_change_price))
const priceHint = computed(() => !canEditPrice.value
  ? t('You are not allowed to edit prices')
  : t('Enable Allow User to Edit Rate in the POS Profile to change prices.'))

const props = defineProps({
  line: Object,
  index: Number,
  promoDiscount: { type: Number, default: 0 },
  promoTitles: { type: Array, default: () => [] },
  bundleDiscount: { type: Number, default: 0 },
  serverDiscount: { type: Number, default: null },
  suggestions: { type: Array, default: () => [] },
})

defineEmits(['suggestion'])

const cart = useCartStore()
const pricingOpen = ref(false), lineCard = ref(null), activeAdjustment = ref('price')
const drawer = ref(null), drawerStyle = ref({})
function positionDrawer() {
  if (!lineCard.value || !pricingOpen.value) return
  const box = lineCard.value.getBoundingClientRect(), width = Math.min(400, innerWidth-24), height = Math.min(drawer.value?.scrollHeight || 360, innerHeight-32)
  drawerStyle.value = {width:width+'px',left:Math.max(12,box.left-width-12)+'px',top:Math.max(12,Math.min(box.top,innerHeight-height-12))+'px',maxHeight:(innerHeight-32)+'px'}
}
function openFromCard(event) { if (!event.target.closest('button,input,select,a')) openPricing() }
function outsideDrawer(event) { if (pricingOpen.value && !lineCard.value?.contains(event.target) && !drawer.value?.contains(event.target)) closePricing(false) }
function otherDrawer(event) { if (event.detail !== lineCard.value) closePricing(false) }
onMounted(() => { document.addEventListener('pointerdown',outsideDrawer);window.addEventListener('esafe:line-editor',otherDrawer);window.addEventListener('resize',positionDrawer);document.addEventListener('scroll',positionDrawer,true) })
onBeforeUnmount(() => { document.removeEventListener('pointerdown',outsideDrawer);window.removeEventListener('esafe:line-editor',otherDrawer);window.removeEventListener('resize',positionDrawer);document.removeEventListener('scroll',positionDrawer,true) })
async function openPricing(section = 'price') {
  window.dispatchEvent(new CustomEvent('esafe:line-editor',{detail:lineCard.value}))
  activeAdjustment.value = props.line.bundle_key ? 'discount' : section
  pricingOpen.value = true
  positionDrawer()
  await nextTick()
  positionDrawer()
  const area = drawer.value?.querySelector('[data-adjust="' + activeAdjustment.value + '"]')
  if (area && !matchMedia('(prefers-reduced-motion:reduce)').matches) {
    area.animate([{ transform:'scale(.98)', background:'color-mix(in srgb,var(--brand) 22%,transparent)' }, { transform:'scale(1)', background:'transparent' }], { duration:320, easing:'cubic-bezier(.22,1.2,.36,1)' })
  }
  area?.querySelector('input:not(:disabled),select:not(:disabled)')?.focus({ preventScroll:true })
}
async function closePricing(restore = true) {
  if (!pricingOpen.value) return
  pricingOpen.value = false
  await nextTick()
  if (restore) lineCard.value?.querySelector('.line-pricing')?.focus({ preventScroll:true })
}
function revealAdjustment() {
  drawer.value?.querySelector('[data-adjust="' + activeAdjustment.value + '"] input:not(:disabled),[data-adjust="' + activeAdjustment.value + '"] select:not(:disabled)')?.focus({preventScroll:true})
}
async function resetPrice() {
  cart.setLinePrice(props.index, '')
  await nextTick()
  drawer.value?.querySelector('[data-adjust="price"] input')?.focus({ preventScroll:true })
}
function changeQuantity(event) {
  if (event.target.value !== '') cart.setQty(props.index, event.target.value)
  event.target.value = props.line.qty
}
const serialOpen = ref(false)

const discountMethod = computed(() => props.line.manual_discount_method || 'percent')
const bundleDiscountMethod = computed(() => props.line.bundle_discount_method || 'percent')
const bundleLines = computed(() => cart.lines.filter((line) => line.bundle_key === props.line.bundle_key))
const isBundleLead = computed(() => bundleLines.value[0] === props.line)
const totalDiscount = computed(() => props.serverDiscount != null
  ? props.serverDiscount
  : (props.promoDiscount || 0) + (props.bundleDiscount || 0) + (cart.discountBreakdown.manual[props.index] || 0))

// The unit price in the sale's currency: the typed one, or the list's.
const listPrice = computed(() => cart.inSale(props.line.price_before_override ?? props.line.price))
const priceText = computed(() =>
  props.line.price_override != null ? String(props.line.price_override) : String(cart.inSale(props.line.price))
)
const amountRate = computed(() => Number(props.line.price) * (cart.saleCurrency.blocked ? 1 : cart.saleCurrency.factor || 1))

function onSerialAdded(serial) {
  serialOpen.value = false
  cart.addItem(props.line, serial)
}

function setDiscount(value) {
  cart.setLineDiscount(props.index, value)
}

function setPrice(event) {
  cart.setLinePrice(props.index, event.target.value)
  event.target.value = priceText.value
}

function setBundleQuantity(qty) {
  try {
    cart.setBundleQty(props.line.bundle_key, qty)
  } catch (error) {
    session.notify(error.message, true)
  }
}

function changeBundleQuantity(event) {
  if (event.target.value !== '') setBundleQuantity(event.target.value)
  event.target.value = props.line.bundle_qty || 1
}
</script>

<style scoped>
.line { border-bottom: 1px solid var(--border); container-type:inline-size; }
.line-main {
  display: grid;
  grid-template-columns:46px minmax(0,1fr) auto auto 32px;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 11px 16px;
  text-align: left;
}
.line-main:focus-within { background: var(--surface-2); }
.line-pricing { display:inline-flex; align-items:center; gap:5px; padding:4px 0; font-size:11px; color:var(--brand-dark); text-align:start; text-decoration:underline; text-underline-offset:3px; }
.inline-stepper { display:grid; grid-template-columns:30px 42px 30px; align-items:center; border:1px solid var(--border); border-radius:8px; overflow:hidden; background:var(--input-bg); }
.inline-stepper button { min-width:0; height:34px; padding:0; font-size:17px; font-weight:600; color:var(--brand-dark); }
.inline-stepper button:hover { background:var(--surface-2); }
.inline-stepper input { width:100%; min-width:0; height:34px; padding:3px 0; text-align:center; border:0; border-radius:0; box-shadow:none; background:transparent; font-size:13px; appearance:textfield; -moz-appearance:textfield; }
.inline-stepper input::-webkit-inner-spin-button,.inline-stepper input::-webkit-outer-spin-button { appearance:none; margin:0; }
.inline-stepper:focus-within { outline:2px solid var(--brand); outline-offset:2px; }
.serial-stepper { grid-template-columns:42px 30px; }
.component-quantity { font-size:12px; color:var(--text-muted); }
.line-amount { padding:5px; min-height:34px; border-radius:6px; white-space:nowrap; }
.line-amount:hover { background:var(--surface-2); }
.line-remove { display:grid; place-items:center; width:32px; height:36px; border-radius:7px; color:var(--text-muted); }
.line-remove:hover { color:var(--red); background:color-mix(in srgb,var(--red) 9%,transparent); }
@container(max-width:460px) {
  .line-main { grid-template-columns:40px minmax(0,1fr) auto 28px; column-gap:7px; row-gap:5px; }
  .line-thumbnail { grid-column:1; grid-row:1/3; --product-art-size:38px !important; }
  .line-info { grid-column:2; grid-row:1; }
  .line-quantity { grid-column:2; grid-row:2; justify-self:start; }
  .line-amount { grid-column:3; grid-row:1/3; padding:2px; }
  .line-remove { grid-column:4; grid-row:1/3; width:28px; }
}
.line-info { flex: 1; min-width: 0; }
.line-name { font-weight: 600; font-size: 13.5px; }
.line-code {
  font-size: 11px;
  font-family: ui-monospace, monospace;
  margin-top: 1px;
}
.line-warranty {
  font-size: 11px;
  font-weight: 600;
  color: var(--brand-soft);
  margin-top: 2px;
}
.line-promos { margin-top: 3px; display: flex; flex-wrap: wrap; gap: 4px; }
.serial-chips { margin-top: 4px; display: flex; flex-wrap: wrap; gap: 4px; }
.serial-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 700;
  font-family: ui-monospace, monospace;
  color: var(--brand-soft);
  background: rgba(0, 176, 185, 0.1);
  border-radius: 999px;
  padding: 2px 8px;
}
.chip-x { font-size: 10px; color: var(--text-muted); padding: 0 2px; }
.chip-x:hover { color: var(--red); }
.bundle-chip-row { margin-top: 3px; }
.bundle-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 700;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.1);
  border-radius: 999px;
  padding: 2px 9px;
}
.bundle-color { color: var(--brand-dark); }
.small { font-size: 12px; }
.line-suggestions {
  margin-top: 4px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.line-suggestion {
  text-align: start;
  font-size: 12px;
  font-weight: 700;
  color: var(--promo);
  background: color-mix(in srgb,var(--brand) 12%,transparent);
  border: 1px solid color-mix(in srgb,var(--brand) 30%,transparent);
  border-radius: 8px;
  padding: 5px 9px;
}
.line-suggestion:hover { background: color-mix(in srgb,var(--brand) 20%,transparent); }
/* Dark mode: a lighter purple on a stronger tint stays legible. */
html[data-theme='dark'] .line-suggestion {
  color: var(--highlight-ink);
  background: color-mix(in srgb,var(--brand) 20%,transparent);
  border-color: color-mix(in srgb,var(--brand) 42%,transparent);
}
html[data-theme='dark'] .line-suggestion:hover { background: color-mix(in srgb,var(--brand) 30%,transparent); }
.line-qty { color: var(--text-muted); font-weight: 600; }
.line-amount { text-align: right; font-weight: 600; }
.struck {
  text-decoration: line-through;
  color: var(--text-muted);
  font-weight: 400;
  font-size: 12px;
}
.discounted { color: var(--promo); }
.small { font-size: 12px; }
.line-edit {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  padding: 4px 16px 14px;
  background: var(--surface-2);
}
.edit-field label {
  display: block;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--text-muted);
  margin-bottom: 4px;
}
.edit-field input {
  width: 70px;
  text-align: center;
  padding: 7px 8px;
}
.edit-field input.price-in { width: 96px; }
.discount-control { display: flex; align-items: center; gap: 4px; }
.discount-control select { width: 82px; padding: 7px 8px; }
.discount-control input { width: 80px; }
.price-hint { flex-basis: 100%; }
.bundle-hint { flex-basis: 100%; }
.reset-price { display: block; color: var(--brand-dark); font-size: 11px; margin-top: 4px; }
.stepper { display: flex; gap: 4px; }
.stepper .btn { padding: 7px 12px; }
.remove { margin-left: auto; color: var(--red); }
</style>

<style scoped>
.line-discount-action { display:inline-flex; gap:4px; align-items:center; font-size:11px; color:var(--brand-dark); padding:4px 6px; border-radius:6px; }
.line-discount-action:hover,.line-discount-action[aria-expanded='true'] { background:color-mix(in srgb,var(--brand) 12%,transparent); }
.line-adjust-shell { display:grid; grid-template-rows:1fr; }
.line-adjust-body { min-height:0; overflow:hidden; }
.line-adjust-enter-active,.line-adjust-leave-active { transition:grid-template-rows 260ms cubic-bezier(.22,1,.36,1),opacity 180ms ease; }
.line-adjust-enter-from,.line-adjust-leave-to { grid-template-rows:0fr; opacity:0; }
.adjustment-heading { display:flex; align-items:center; justify-content:space-between; padding:4px 12px 0; font-size:11px; color:var(--text-muted); }
.adjustment-heading .btn { font-size:11px; padding:5px 8px; }
.line-adjust-body .line-edit { padding:8px 12px 12px; background:transparent; gap:12px; }
.line-adjust-body .edit-field { flex:1 1 120px; min-width:0; border-radius:8px; }
.line-adjust-body .edit-field input { width:100%; }
.line-adjust-body .discount-control input { min-width:0; }
.adjust-price [data-adjust='price'],.adjust-amount [data-adjust='amount'],.adjust-discount [data-adjust='discount'] { outline:1px solid var(--brand-soft); outline-offset:5px; border-radius:6px; }
@media(prefers-reduced-motion:reduce) { .line-adjust-enter-active,.line-adjust-leave-active { transition:none; } }
</style>
