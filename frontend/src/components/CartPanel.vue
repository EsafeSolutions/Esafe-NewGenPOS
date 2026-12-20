<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <aside class="cart card" :class="{ 'cart-expanded': mobileExpanded }">
    <button type="button" class="mobile-cart-toggle" :aria-expanded="mobileExpanded" @click="mobileExpanded = !mobileExpanded">
      <span>{{ t(mobileExpanded ? 'Hide basket' : 'Show basket') }} · {{ cart.itemCount }}</span><Icon :name="mobileExpanded ? 'chevron-down' : 'chevron-up'" />
    </button>
    <div class="cart-heading"><h2>{{ t('Current sale') }}</h2>
      <button type="button" class="customer-row customer-face" data-tour="cart-customer" aria-keyshortcuts="F3" :aria-label="cart.customer?.customer_name ? t('Change customer: {name}', { name: cart.customer.customer_name }) : t('Add a customer')" :title="cart.customer?.customer_name || cart.receiptContact || t('Add a customer (F3)')" @click="customerOpen = true">
        <img v-if="customerImage && failedCustomerImage !== customerImage" :src="customerImage" alt="" @error="failedCustomerImage = customerImage" />
        <Icon v-else name="person" :size="20" />
      </button>
      <button v-if="cart.customer" type="button" class="btn btn-ghost btn-icon" :aria-label="t('Remove customer')"
        :title="t('Remove customer')" @click="cart.setCustomer(null)"><Icon name="close" /></button>
      <button v-else-if="cart.receiptContact" type="button" class="btn btn-ghost btn-icon" :aria-label="t('Remove receipt contact')"
        :title="t('Remove receipt contact')" @click="cart.receiptContact = ''"><Icon name="close" /></button>
    </div>

    <!-- The customer is billed in a currency this till can't sell in: say so
         now, not at payment (the server refuses such a sale). -->
    <div v-if="cart.saleCurrency.blocked" class="currency-warn">
      {{
        session.multiCurrency.enabled
          ? t('{name} is billed in {currency}, which this till does not sell in. Add it in Settings, General, Other currencies, or choose another customer.', { name: cart.customer?.customer_name, currency: cart.saleCurrency.currency })
          : t('{name} is billed in {currency}. Switch on Other currencies in Settings, General, or choose another customer.', { name: cart.customer?.customer_name, currency: cart.saleCurrency.currency })
      }}
    </div>

    <div v-if="session.saleCurrencies.length || session.settings.delivery_apps?.length || cart.appType" class="channel-row">
      <!-- Sell in another currency: a walk-in paying in dollars is sold to the
           dollar walk-in customer. A named customer buys in their own. -->
      <select
        v-if="session.saleCurrencies.length"
        class="currency-select"
        data-tour="cart-currency"
        :value="cart.saleCurrency.currency"
        :disabled="!cart.currencySwitchable"
        :title="cart.currencySwitchable ? t('Sell in') : t('This customer buys in {currency}', { currency: cart.saleCurrency.currency })"
        @change="cart.setSaleCurrency($event.target.value)"
      >
        <option :value="session.multiCurrency.outlet_currency || session.currency">
          {{ session.multiCurrency.outlet_currency || session.currency }}
        </option>
        <option v-for="c in session.saleCurrencies" :key="c.currency" :value="c.currency">
          {{ c.currency }}
        </option>
      </select>
      <select v-if="session.settings.delivery_apps?.length || cart.appType" :aria-label="t('Channel')"
        :value="cart.appType || ''" :disabled="cart.saleCurrency.foreign" @change="cart.setChannel($event.target.value || null)">
        <option value="">{{ t('Walk-in') }}</option>
        <option v-for="app in session.settings.delivery_apps" :key="app.app_name" :value="app.app_name">
          {{ app.app_name }}
        </option>
      </select>
      <input
        v-if="cart.appType"
        v-model="cart.orderId"
        class="order-id"
        :placeholder="cart.activeApp?.require_order_id ? t('Order ID *') : t('Order ID')"
      />
    </div>
    <div v-if="cart.activePriceList && cart.activePriceList !== session.priceList" class="pricebook-note">
      {{ t('Prices from') }} <strong>{{ cart.activePriceList }}</strong>
    </div>

    <div
      v-if="session.salesPersons.length && session.settings.salesperson_mode !== 'Off'"
      class="salesperson-row"
      data-tour="cart-salesperson"
      :class="{ needed: session.settings.salesperson_mode === 'Required' && !cart.salesPerson }"
    >
      <span class="muted small">{{ t('Salesperson') }}<template v-if="session.settings.salesperson_mode === 'Required'"> *</template></span>
      <template v-if="cart.salesPerson">
        <span class="sp-chip">
          {{ selectedSalesPersonLabel }}
          <button class="chip-x" @click="cart.salesPerson = null"><Icon name="close" /></button>
        </span>
      </template>
      <template v-else>
        <input
          v-model="spQuery"
          list="sp-options"
          :placeholder="t('Name or number…')"
          @change="pickSalesPerson"
        />
        <datalist id="sp-options">
          <option v-for="sp in session.salesPersons" :key="sp.name" :value="spLabel(sp)" />
        </datalist>
      </template>
    </div>

    <div class="lines" data-tour="cart-lines">
      <div v-if="!cart.lines.length" class="empty">
        {{ t('Cart is empty') }}
      </div>
      <CartLine
        v-for="(line, i) in cart.lines"
        :key="(line.bundle_key || '') + line.item_code + i"
        :line="line"
        :index="i"
        :promo-discount="evaluation.line_discounts[i]"
        :promo-titles="evaluation.line_promotions[i]"
        :bundle-discount="cart.bundleBreakdown.discounts[i]"
        :server-discount="session.settings.enable_erp_pricing_rules ? cart.erpPricingLineDiscount(i) : null"
        :suggestions="cart.lineSuggestions[i]"
        @suggestion="onSuggestion"
      />
    </div>

    <!-- Everything under the goods. It takes only the room it needs and
         scrolls on a short screen, so the lines above always keep theirs. -->
    <div class="cart-foot">
      <div v-if="cart.basketSuggestions.length" class="suggestions">
        <button
          v-for="(suggestion, i) in cart.basketSuggestions"
          :key="i"
          class="suggestion"
          :title="suggestion.title"
          @click="onSuggestion(suggestion)"
        >
          <span class="bulb"><Icon name="bulb" /></span>
          <span>{{ suggestion.message }}</span>
        </button>
      </div>

      <div class="totals" data-tour="cart-totals">
        <!-- The breakdown folds away under one line: the total, with what was
             saved beside the toggle. Opened or not, it is remembered here. -->
        <div v-if="cart.lines.length" class="totals-head">
          <button type="button" class="details-toggle" :aria-expanded="detailsOpen ? 'true' : 'false'" @click="toggleDetails">
            {{ detailsOpen ? t('Hide details') : t('Details') }} <span class="chev">{{ detailsOpen ? '▴' : '▾' }}</span>
          </button>
          <span v-if="!detailsOpen && savings > 0.005" class="saved">{{ t('Saved {amount}', { amount: cart.show(savings) }) }}</span>
        </div>
        <template v-if="detailsOpen && cart.lines.length">
          <div class="row">
            <span>{{ t('Subtotal') }}</span>
            <span>{{ cart.show(cart.subtotal) }}</span>
          </div>
          <div v-if="session.settings.enable_erp_pricing_rules && cart.erpPricingDiscount > 0" class="row promo-row">
            <span class="promo-badge"><Icon name="tag" /> {{ t('ERPNext automatic discounts') }}<template v-if="cart.erpPricingRules.length"> · {{ cart.erpPricingRules.join(', ') }}</template></span>
            <span>-{{ cart.show(cart.erpPricingDiscount) }}</span>
          </div>
          <div v-for="promo in evaluation.applied" :key="promo.name" class="row promo-row">
            <span class="promo-badge"><Icon name="star" /> {{ promo.title }}</span>
            <span>-{{ cart.show(promo.savings) }}</span>
          </div>
          <div v-for="bundle in cart.bundleBreakdown.applied" :key="bundle.key" class="row bundle-row">
            <span class="bundle-badge-sm"><Icon name="gift" /> {{ bundle.title }}</span>
            <span>-{{ cart.show(bundle.savings) }}</span>
          </div>
          <div v-if="cart.manualDiscountTotal > 0" class="row promo-row">
            <span class="muted">{{ t('Manual discounts') }}</span>
            <span>-{{ cart.show(cart.manualDiscountTotal) }}</span>
          </div>
          <div v-if="cart.orderDiscountTotal > 0" class="row promo-row">
            <span class="muted">{{ t('Order discount') }}<template v-if="cart.orderDiscountMethod !== 'amount'"> ({{ cart.orderDiscountPercent }}%)</template></span>
            <span>-{{ cart.show(cart.orderDiscountTotal) }}</span>
          </div>
          <div v-for="tax in cart.taxBreakdown.exclusive" :key="'x' + tax.description" class="row">
            <span class="muted">{{ tax.description }}</span>
            <span>+{{ cart.show(tax.amount) }}</span>
          </div>
          <div v-for="tax in cart.taxBreakdown.included" :key="'i' + tax.description" class="row tax-included">
            <span class="muted">{{ t('{description} (included)', { description: tax.description }) }}</span>
            <span class="muted">{{ cart.show(tax.amount) }}</span>
          </div>
          <div v-if="cart.serviceCharge > 0" class="row">
            <span class="muted">{{ t('Service charge ({pct}%)', { pct: session.settings.service_charge_percent }) }}</span>
            <span>+{{ cart.show(cart.serviceCharge) }}</span>
          </div>
        </template>
        <div class="row grand">
          <span>{{ t('Total') }} <span class="muted small">{{ t('({count} items)', { count: cart.itemCount }) }}</span></span>
          <span>{{ cart.show(cart.total) }}</span>
        </div>
        <!-- The same total in other money: the local value of a sale in another
             currency, and the equivalents the shop chose to show, on one line. -->
        <div v-if="equivalents.length" class="row equiv">
          <span class="muted">≈</span>
          <span class="muted equiv-values">
            <span v-for="eq in equivalents" :key="eq.currency" :title="eq.label">{{ money(eq.amount, eq.currency) }}</span>
          </span>
        </div>
      </div>
    </div>

    <div class="cart-bottom-tools">
    <div class="actions">
      <!-- Parking keeps a basket for later today. A HOLD keeps the goods for a
           customer who is paying for them over time. -->
      <button
        v-if="session.settings.enable_layaway && session.permissions.can_hold_goods !== false"
        type="button" class="btn btn-outline btn-icon"
        :disabled="!cart.lines.length || session.offline || !session.registerOpen"
        :title="t('Hold these goods for a customer paying over time')"
        :aria-label="t('Hold')"
        @click="$emit('hold')"
      >
        <Icon name="hourglass" />
      </button>
      <button type="button" class="btn btn-outline btn-icon" :disabled="!cart.lines.length"
        :title="t('Discard')" :aria-label="t('Discard')" @click="discard">
        <Icon name="trash" />
      </button>
      <button
        type="button" class="btn btn-outline btn-icon"
        :disabled="session.offline || !session.registerOpen || session.permissions.sell === false || !!session.sellBlockedBy || session.shiftComputerBlocked"
        :title="t('Sell a gift card')"
        :aria-label="t('Sell a gift card')"
        @click="giftCardOpen = true"
      >
        <Icon name="gift" />
      </button>
      <AutoReceiptToggle />
    </div>
    <div class="cart-controls">
      <!-- Coupon, order discount and note: one tap opens the field. A button
           that holds something (a coupon, a discount, a note) stays lit. -->
      <div class="cart-tools" data-tour="cart-tools">
        <button
          type="button"
          class="tool btn-icon"
          :class="{ on: tool === 'coupon' || cart.couponCodes.length }"
          :title="t('Coupon')" :aria-label="t('Coupon')"
          :aria-expanded="tool === 'coupon' ? 'true' : 'false'"
          @click="toggleTool('coupon')"
        >
          <Icon name="ticket" />
          <span v-if="cart.couponCodes.length" class="tool-count">{{ cart.couponCodes.length }}</span>
        </button>
        <button
          v-if="session.settings.enable_order_discount"
          type="button"
          class="tool btn-icon"
          :class="{ on: tool === 'discount' || cart.orderDiscountTotal > 0 }"
          :title="discountLabel" :aria-label="discountLabel"
          :disabled="!cart.lines.length"
          :aria-expanded="tool === 'discount' ? 'true' : 'false'"
          @click="toggleTool('discount')"
        >
          <Icon name="tag" />
          <span v-if="cart.orderDiscountTotal > 0" class="tool-dot" />
        </button>
        <button
          type="button"
          class="tool btn-icon"
          :class="{ on: tool === 'note' || cart.note }"
          :title="cart.note || t('Note')" :aria-label="t('Note')"
          :aria-expanded="tool === 'note' ? 'true' : 'false'"
          @click="toggleTool('note')"
        >
          <Icon name="report" />
          <span v-if="cart.note" class="tool-dot" />
        </button>
      </div>

      <div v-if="tool === 'coupon'" class="tool-panel coupon-row">
        <span v-for="code in cart.couponCodes" :key="code" class="coupon-chip">
          <Icon name="ticket" /> {{ code }}
          <button class="chip-x" @click="cart.removeCoupon(code)"><Icon name="close" /></button>
        </span>
        <form class="coupon-form" @submit.prevent="applyCoupon">
          <input ref="toolInput" v-model="couponInput" :placeholder="t('Coupon code')" />
          <button type="submit" class="btn btn-outline" :disabled="!couponInput.trim()">{{ t('Apply') }}</button>
        </form>
      </div>
      <div v-if="tool === 'discount' && session.settings.enable_order_discount" class="tool-panel row order-discount-row">
        <span class="muted">{{ t('Order discount') }}</span>
        <span class="od-control">
          <select :aria-label="t('Order discount method')" :value="cart.orderDiscountMethod" :disabled="session.permissions.can_edit_price === false" @change="cart.setOrderDiscount(0, $event.target.value)">
            <option value="percent">%</option>
            <option value="amount">{{ t('Direct') }}</option>
          </select>
          <input
            ref="toolInput"
            type="number"
            min="0"
            :max="cart.orderDiscountMethod === 'percent' ? 100 : undefined"
            step="0.01"
            :aria-label="t('Order discount value')"
            inputmode="decimal"
            class="od-input"
            :value="(cart.orderDiscountMethod === 'amount' ? cart.orderDiscountAmount : cart.orderDiscountPercent) || ''"
            placeholder="0"
            :disabled="session.permissions.can_edit_price === false"
            @input="cart.setOrderDiscount($event.target.value)"
            @keydown.enter="tool = ''"
          />
          <span class="od-pct">{{ cart.orderDiscountMethod === 'amount' ? cart.saleCurrency.currency : '%' }}</span>
          <span v-if="cart.orderDiscountTotal > 0" class="od-amt"
            >-{{ cart.show(cart.orderDiscountTotal) }}</span
          >
        </span>
      </div>
      <div v-if="tool === 'note'" class="tool-panel cart-note">
        <input
          ref="toolInput"
          v-model="cart.note"
          :placeholder="t('Add a note for this sale (optional)')"
          maxlength="280"
          @keydown.enter="tool = ''"
        />
      </div>
    </div>

      <div class="cart-utility-actions"><slot name="header-actions" /></div>
    </div>

    <div class="checkout-actions" :class="{ 'with-invoice': session.settings.enable_regular_invoices }">
      <router-link v-if="canPrint" to="/printing" class="btn btn-outline btn-icon checkout-print" :title="t('Printing')" :aria-label="t('Printing')"><svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9V3h12v6M6 18H3V9h18v9h-3M6 14h12v7H6zM17 12h1" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg></router-link>
      <button type="button" class="btn btn-outline btn-icon" data-tour="cart-park" :disabled="!cart.lines.length"
        :title="t('Park')" :aria-label="t('Park')" aria-keyshortcuts="F6" @click="$emit('park')">
        <Icon name="pause" /><kbd class="key-hint" aria-hidden="true">F6</kbd>
      </button>
      <button
        v-magnetic type="button" class="btn btn-primary pay"
        data-tour="cart-pay"
        aria-keyshortcuts="F4"
        :disabled="!cart.lines.length || !session.registerOpen || session.permissions.sell === false || !!session.sellBlockedBy || session.shiftComputerBlocked || (session.invoiceMode === 'Sales Invoice' && !session.settings.enable_regular_invoices)"
        :title="session.permissions.sell === false ? t('You do not have permission to make sales') : (session.invoiceMode === 'Sales Invoice' && !session.settings.enable_regular_invoices ? t('Regular Sales Invoices are turned off in Modules & Features') : '')"
        @click="$emit('pay')"
      >
        <span>{{ t('Pay') }}&nbsp;&nbsp;{{ cart.show(cart.total) }}</span> <kbd class="key-hint" aria-hidden="true">F4</kbd>
      </button>
      <button
        v-if="session.settings.enable_regular_invoices"
        type="button" class="btn btn-outline invoice-action"
        :title="t('Create a customer invoice to be paid later')"
        :aria-label="t('Create customer invoice')"
        :disabled="!cart.lines.length || !cart.customer || session.offline || cart.submitting || session.permissions.sell === false || !!session.sellBlockedBy"
        @click="$emit('invoice')"
      >
        {{ t('Invoice') }}
      </button>
      <button
        v-if="session.settings.enable_quotations"
        type="button" class="btn btn-outline quotation"
        :title="t('Create QT')" :aria-label="t('Create QT')"
        :disabled="!cart.lines.length || session.offline || cart.submitting || session.permissions.sell === false || !!session.sellBlockedBy"
        @click="$emit('quotation')"
      >
        {{ t('QT') }}
      </button>
    </div>

    <CustomerModal v-if="customerOpen" @close="customerOpen = false" />
    <SellGiftCardModal
      v-if="giftCardOpen"
      @close="giftCardOpen = false"
      @done="onGiftCardSold"
    />
  </aside>
</template>

<script setup>
import Icon from './Icon.vue'
import AutoReceiptToggle from './AutoReceiptToggle.vue'
import { ref, computed, nextTick } from 'vue'
import { t } from '../i18n'
import { useCartStore } from '../stores/cart'
import { useSessionStore } from '../stores/session'
import { useCatalogStore } from '../stores/catalog'
import { money } from '../format'
import CartLine from './CartLine.vue'
import CustomerModal from './CustomerModal.vue'
import SellGiftCardModal from './SellGiftCardModal.vue'

const emit = defineEmits(['pay', 'park', 'hold', 'receipt', 'quotation', 'invoice'])

const cart = useCartStore()
const session = useSessionStore()
const catalog = useCatalogStore()
const canPrint = computed(() => session.permissions.settings || (!session.reportsOnly && (session.settings.esafe_printing?.silent || session.permissions.print_catalogue || session.settings.enable_labels && session.permissions.print_labels)))
const customerImage = computed(() => cart.customer?.image || cart.customer?.customer_image || '')
const failedCustomerImage = ref('')
const customerOpen = ref(false)
const mobileExpanded = ref(false)
const couponInput = ref('')
const giftCardOpen = ref(false)

// One of coupon, discount or note open above the lines, or none.
const tool = ref('')
const discountLabel = computed(() => {
  if (cart.orderDiscountTotal <= 0) return t('Discount')
  return cart.orderDiscountMethod === 'amount'
    ? t('Discount') + ' ' + cart.show(cart.orderDiscountTotal)
    : t('Discount {pct}%', { pct: cart.orderDiscountPercent })
})
const toolInput = ref(null)
async function toggleTool(name) {
  tool.value = tool.value === name ? '' : name
  if (!tool.value) return
  await nextTick()
  const el = Array.isArray(toolInput.value) ? toolInput.value[0] : toolInput.value
  if (el && el.focus) el.focus()
}

// The breakdown under the total: folded unless this device opened it.
const DETAILS_KEY = 'esafepos-cart-details'
function detailsRemembered() {
  try {
    return localStorage.getItem(DETAILS_KEY) === '1'
  } catch {
    return false
  }
}
const detailsOpen = ref(detailsRemembered())
function toggleDetails() {
  detailsOpen.value = !detailsOpen.value
  try {
    localStorage.setItem(DETAILS_KEY, detailsOpen.value ? '1' : '0')
  } catch {
    /* private window: open or closed until the tab closes */
  }
}
// What the folded breakdown saves the customer, shown beside the toggle.
const savings = computed(
  () => session.settings.enable_erp_pricing_rules && cart.serverQuoteSavings != null
    ? cart.serverQuoteSavings
    : cart.erpPricingDiscount + cart.promoSavings + cart.bundleSavings + cart.manualDiscountTotal + cart.orderDiscountTotal
)

function onGiftCardSold(receipt) {
  giftCardOpen.value = false
  emit('receipt', receipt)
}

const evaluation = computed(() => cart.evaluation)

// The total in other money. A sale in another currency always shows what it
// comes to locally (change and card payments are local). A local sale shows
// the currencies the shop ticked "Show the equivalent" for.
const equivalents = computed(() => {
  const mc = session.multiCurrency || {}
  if (!mc.enabled || !cart.lines.length) return []
  const sale = cart.saleCurrency
  if (sale.blocked) return []
  const outletRate = mc.outlet_rate || 0
  if (!outletRate) return []
  const inCompany = cart.total * outletRate // the total in company currency
  const out = []
  if (sale.foreign && sale.currency !== mc.company_currency) {
    out.push({
      currency: mc.company_currency,
      amount: round2(inCompany),
      label: t('In {currency}', { currency: mc.company_currency }),
    })
  }
  for (const c of session.saleCurrencies) {
    if (!c.show_equivalent || c.currency === sale.currency || c.currency === mc.company_currency) continue
    out.push({
      currency: c.currency,
      amount: round2(inCompany / c.rate),
      label: t('In {currency}', { currency: c.currency }),
    })
  }
  return out
})

function round2(n) {
  return Math.round((n + Number.EPSILON) * 100) / 100
}
const spQuery = ref('')

function spLabel(sp) {
  return sp.sales_person_no
    ? `${sp.sales_person_name} #${sp.sales_person_no}`
    : sp.sales_person_name
}

const selectedSalesPersonLabel = computed(() => {
  const sp = session.salesPersons.find((s) => s.name === cart.salesPerson)
  return sp ? spLabel(sp) : cart.salesPerson
})

function pickSalesPerson() {
  const query = spQuery.value.trim().toLowerCase()
  if (!query) return
  const found = session.salesPersons.find(
    (sp) =>
      spLabel(sp).toLowerCase() === query ||
      sp.sales_person_name.toLowerCase() === query ||
      String(sp.sales_person_no || '').toLowerCase() === query
  )
  if (found) {
    cart.salesPerson = found.name
    spQuery.value = ''
  }
}

async function applyCoupon() {
  try {
    const promo = await cart.addCoupon(couponInput.value)
    couponInput.value = ''
    tool.value = ''
    if (promo) session.notify(t('Coupon applied: {title}', { title: promo.title }))
  } catch (e) {
    session.notify(e.message, true)
  }
}

function onSuggestion(suggestion) {
  // Clicking a suggestion pulls the suggested product up in the grid
  if (suggestion.target) catalog.setSearch(suggestion.target)
}

const customerInitials = computed(() => {
  const name = cart.customer?.customer_name
  if (!name) return '+'
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join('')
    .toUpperCase()
})

function discard() {
  if (confirm(t('Discard this sale?'))) cart.clear()
}
</script>

<style scoped>
.cart {
  width: clamp(276px, 28%, 432px);
  height: calc(100% - 20px);
  max-height: calc(100% - 20px);
  min-width: 0;
  margin-block: 10px;
  margin-inline-end: 10px;
  background: color-mix(in srgb, var(--card-bg) 96%, var(--brand));
  box-shadow: var(--shadow-md);
  border-color: color-mix(in srgb, var(--border) 74%, var(--brand));
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  overflow: hidden;
}
@media (max-width: 900px) {
  .cart {
    width: auto;
    height: auto;
    max-height: calc(100dvh - 72px);
    min-height: 400px;
    margin: 0 10px 10px;
  }
  .cart .cart-foot { flex-shrink: 0; }
}
@media (max-width: 700px) {
  .cart { margin: 0 8px 8px; }
}
.cart-header {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-bottom: 1px solid var(--border);
}
.customer-row {
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  gap: 7px;
  padding: 4px;
  min-width: 0;
  border-radius: 8px;
  text-align: start;
  cursor: pointer;
}
.customer-row:focus-visible { outline: 2px solid var(--brand); }
.customer-row:hover { background: var(--surface-2); }
.avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--brand-soft);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  flex-shrink: 0;
}
.customer-meta { flex: 1; min-width: 0; }
.customer-name { display: block; font-size: 13px; font-weight: 700; overflow-wrap: anywhere; }
.customer-meta > .small { display: block; }
.small { font-size: 12px; }
.channel-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 10px;
  border-bottom: 1px solid var(--border);
}
.channel-row select { flex: 1; padding: 6px 10px; font-size: 13px; min-width: 0; }
.channel-row .currency-select { flex: 0 0 auto; width: auto; font-weight: 700; }
.ccy-tag {
  display: inline-block;
  font-size: 11px;
  font-weight: 800;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.1);
  border-radius: 999px;
  padding: 1px 8px;
  margin-inline-end: 4px;
}
.currency-warn {
  padding: 8px 16px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--red);
  background: rgba(226, 48, 48, 0.08);
  border-bottom: 1px solid var(--border);
}
.equiv { font-size: 13px; padding-top: 0; }
.order-id { flex: 1 1 90px; min-width: 0; padding: 6px 10px; font-size: 13px; }
.exchange-btn {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-muted);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 6px 12px;
  white-space: nowrap;
}
.exchange-btn:hover { color: var(--brand-dark); border-color: var(--brand); }

.cart-note input { width: 100%; font-size: 13px; }
.pricebook-note {
  padding: 6px 16px;
  font-size: 12px;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.06);
  border-bottom: 1px solid var(--border);
}
.salesperson-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 16px;
  border-bottom: 1px solid var(--border);
}
.salesperson-row input { flex: 1; padding: 6px 10px; font-size: 13px; }
.salesperson-row.needed input { border-color: var(--amber); }
.sp-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.08);
  border-radius: 999px;
  padding: 4px 11px;
}
.lines {
  flex: 1 1 auto;
  overflow-y: auto;
  min-height: 0;
}
.cart-foot {
  flex: 0 0 auto;
  max-height: 34%;
  min-height: 0;
  overflow-y: auto;
  border-top: 1px solid var(--border);
}
.cart-controls { max-height: min(180px, 28vh); overflow: auto; border-bottom: 1px solid var(--border); }
.actions,
.checkout-actions {
  flex-shrink: 0;
  border-top: 1px solid var(--border);
}
.cart-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 5px 10px;
}
.tool {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  position: relative;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--text-muted);
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 9px;
  cursor: pointer;
}
.tool:hover:not(:disabled) { color: var(--brand-dark); border-color: var(--brand); }
.tool:disabled { opacity: 0.5; cursor: default; }
.tool.on {
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.08);
  border-color: rgba(19, 167, 149, 0.35);
}
html[data-theme='dark'] .tool.on { color: var(--brand-dark); background: color-mix(in srgb, var(--brand) 16%, transparent); }
.tool-count {
  position: absolute;
  inset-block-start: -3px;
  inset-inline-end: -4px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--brand);
  color: var(--on-brand);
  font-size: 10.5px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.tool-dot { position: absolute; inset-block-start: 4px; inset-inline-end: 4px; width: 6px; height: 6px; border-radius: 50%; background: var(--brand); }
.tool-panel { padding: 0 16px 8px; }
.totals-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 2px;
}
.details-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-weight: 700;
  color: var(--text-muted);
  background: transparent;
  padding: 2px 0;
  cursor: pointer;
}
.details-toggle:hover { color: var(--brand-dark); }
.chev { font-size: 10px; }
.saved { font-size: 12px; font-weight: 700; color: var(--promo); }
html[data-theme='dark'] .saved { color: var(--highlight-ink); }
.equiv-values { display: inline-flex; flex-wrap: wrap; justify-content: flex-end; gap: 4px 12px; }
.suggestions {
  padding: 8px 16px 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.suggestion {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  text-align: start;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--promo);
  background: rgba(53, 104, 212, 0.12);
  border: 1px solid rgba(53, 104, 212, 0.3);
  border-radius: var(--radius);
  padding: 8px 10px;
}
.suggestion:hover { background: rgba(53, 104, 212, 0.2); }
/* Dark mode: a lighter purple on a stronger tint stays legible. */
html[data-theme='dark'] .suggestion {
  color: var(--highlight-ink);
  background: rgba(150, 100, 255, 0.2);
  border-color: rgba(150, 100, 255, 0.42);
}
html[data-theme='dark'] .suggestion:hover { background: rgba(150, 100, 255, 0.3); }
.bulb { flex-shrink: 0; }
.coupon-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.coupon-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 700;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.1);
  border-radius: 999px;
  padding: 3px 10px;
}
.chip-x { font-size: 10px; color: var(--text-muted); padding: 0 2px; }
.chip-x:hover { color: var(--red); }
.coupon-form { display: flex; gap: 6px; flex: 1; min-width: 170px; }
.coupon-form input { flex: 1; padding: 6px 10px; font-size: 12.5px; text-transform: uppercase; }
.coupon-form .btn { padding: 6px 12px; font-size: 12.5px; }
.empty {
  text-align: center;
  padding: 32px 12px;
  color: var(--text-muted);
}
.totals {
  padding: 6px 10px 3px;
}
.row {
  display: flex;
  justify-content: space-between;
  padding: 4px 0;
}
.promo-row { color: var(--promo); font-weight: 600; }
.bundle-row { color: var(--brand-dark); font-weight: 600; }
.tax-included { font-size: 12px; }
.order-discount-row { align-items: center; flex-wrap: wrap; gap: 8px; padding: 0 16px 8px; }
.od-control { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 4px; }
.od-control select { width: 82px; padding: 3px 6px; font-size: 13px; }
.od-input {
  width: 80px;
  padding: 3px 6px;
  font-size: 13px;
  text-align: right;
  border: 1px solid var(--border);
  border-radius: 8px;
}
.od-input:disabled { opacity: 0.5; }
.od-pct { color: var(--text-muted); font-size: 12px; }
.od-amt { color: var(--promo); font-weight: 700; margin-inline-start: 6px; }
.bundle-badge-sm {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: rgba(19, 167, 149, 0.1);
  font-size: 11.5px;
  font-weight: 700;
  border-radius: 999px;
  padding: 2px 9px;
}
.grand {
  font-size: 19px;
  font-weight: 800;
  padding-top: 8px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  padding: 5px 10px;
}
.checkout-actions {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 6px;
  padding: 3px 10px 10px;
}
.checkout-actions.with-invoice { grid-template-columns: minmax(0, 1fr) auto auto; }
.checkout-actions .invoice-action { min-width: 72px; }
.checkout-actions .btn {
  min-height: 44px;
  padding: 7px 12px;
}
</style>
