<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <div class="line" :class="{ expanded }">
    <button class="line-main" @click="expanded = !expanded">
      <div class="line-info">
        <div class="line-name">{{ line.item_name }}</div>
        <div class="line-code muted">
          {{ line.item_code }}<template v-if="line.barcode"> · <Icon name="barcode" /> {{ line.barcode }}</template>
        </div>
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
      <div class="line-qty">×{{ line.qty }} {{ line.selling_uom || line.uom }}</div>
      <div class="line-amount">
        <div :class="{ struck: totalDiscount > 0 }">{{ cart.show(line.price * line.qty) }}</div>
        <div v-if="totalDiscount > 0" class="discounted" :class="{ 'bundle-color': line.bundle_key }">
          {{ cart.show(line.price * line.qty - totalDiscount) }}
        </div>
      </div>
    </button>

    <BatchPicker v-if="line.has_batch_no" :id="'line-batch-' + index" :item-code="line.item_code" :model-value="line.batch_no" @update:model-value="cart.lines[index].batch_no = $event" />
    <div v-if="expanded && line.bundle_key" class="line-edit">
      <template v-if="isBundleLead">
        <div class="edit-field">
          <label :for="`bundle-qty-${index}`">{{ bundleLines.length === 1 ? t('Packs') : t('Bundles') }}</label>
          <div class="stepper">
            <button class="btn btn-outline" :aria-label="t('Decrease bundle quantity')" @click="setBundleQuantity((line.bundle_qty || 1) - 1)">−</button>
            <input :id="`bundle-qty-${index}`" type="number" min="0" step="1" inputmode="numeric"
              :value="line.bundle_qty || 1" @change="changeBundleQuantity($event)" />
            <button class="btn btn-outline" :aria-label="t('Increase bundle quantity')" @click="setBundleQuantity((line.bundle_qty || 1) + 1)">+</button>
          </div>
        </div>
        <div class="edit-field discount-field">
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
      <button class="btn btn-ghost remove" @click="cart.removeBundle(line.bundle_key)">
        {{ t('Remove bundle') }}
      </button>
    </div>
    <div v-else-if="expanded" class="line-edit">
      <div class="edit-field">
        <label :for="`line-qty-${index}`">{{ t('Quantity') }}<template v-if="line.selling_uom || line.uom"> ({{ line.selling_uom || line.uom }})</template></label>
        <div v-if="line.has_serial_no" class="stepper">
          <input :id="`line-qty-${index}`" type="number" :value="line.qty" disabled :title="t('Quantity follows scanned serials')" />
          <button class="btn btn-outline" @click="serialOpen = true">{{ t('+ Scan serial') }}</button>
        </div>
        <div v-else class="stepper">
          <button class="btn btn-outline" @click="cart.setQty(index, line.qty - 1)">−</button>
          <input
            :id="`line-qty-${index}`"
            type="number"
            min="0"
            :step="line.whole_qty ? 1 : 'any'"
            :value="line.qty"
            @change="cart.setQty(index, $event.target.value)"
          />
          <button class="btn btn-outline" @click="cart.setQty(index, line.qty + 1)">+</button>
        </div>
      </div>
      <QuantityAmountField v-if="!line.has_serial_no" :id="`line-amount-${index}`" compact
        :quantity="line.qty" :unit-price="amountRate" :currency="cart.saleCurrency.currency"
        :unit="line.selling_uom || line.uom" :whole-quantity="Boolean(line.whole_qty)"
        :disabled="cart._pricePending && line.price_override == null"
        @update:quantity="cart.setQty(index, $event)" />
      <!-- A price typed for this line: the outlet allows it (POS Profile, Allow
           User to Edit Rate) and the person may edit prices. -->
      <div class="edit-field">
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
        <button v-if="canChangePrice && line.price_override != null" class="reset-price" @click="cart.setLinePrice(index, '')">{{ t('Reset price') }}</button>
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
      <button class="btn btn-ghost remove" @click="cart.removeLine(index)">{{ t('Remove') }}</button>
      <div v-if="!canChangePrice" class="price-hint muted small">{{ priceHint }}</div>
    </div>

    <SerialModal
      v-if="serialOpen"
      :item="line"
      @close="serialOpen = false"
      @add="onSerialAdded"
    />
  </div>
</template>

<script setup>
import BatchPicker from './BatchPicker.vue'
import Icon from './Icon.vue'
import QuantityAmountField from './QuantityAmountField.vue'
import { ref } from 'vue'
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
const expanded = ref(false)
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
.line { border-bottom: 1px solid var(--border); }
.line-main {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  width: 100%;
  padding: 11px 16px;
  text-align: left;
}
.line-main:hover { background: var(--surface-2); }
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
  background: rgba(53, 104, 212, 0.12);
  border: 1px solid rgba(53, 104, 212, 0.3);
  border-radius: 8px;
  padding: 5px 9px;
}
.line-suggestion:hover { background: rgba(53, 104, 212, 0.2); }
/* Dark mode: a lighter purple on a stronger tint stays legible. */
html[data-theme='dark'] .line-suggestion {
  color: #c9b0ff;
  background: rgba(150, 100, 255, 0.2);
  border-color: rgba(150, 100, 255, 0.42);
}
html[data-theme='dark'] .line-suggestion:hover { background: rgba(150, 100, 255, 0.3); }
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
