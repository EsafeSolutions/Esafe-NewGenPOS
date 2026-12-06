<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <dialog ref="paymentDialog" class="pay-overlay" aria-labelledby="payment-title" @cancel.prevent="closePayment">
    <header class="pay-header">
      <button class="btn-ghost back" :disabled="cart.submitting || switching" @click="closePayment">‹ {{ t('Back to sale') }}</button>
      <h2 id="payment-title" class="pay-title">{{ t('Amount to Pay') }}</h2>
      <div />
    </header>

    <ProcessingProgress v-if="cart.submitting || switching" class="pay-progress" :label="cart.submitting ? exchange ? t('Completing exchange…') : t('Completing sale…') : t('Updating payment…')" :detail="t('Please wait for the result before starting another sale.')" />
    <div class="pay-body" :inert="cart.submitting || switching || customerOpen || displayControlsOpen">
      <div class="payment-tools">
        <button type="button" class="btn btn-outline payment-customer" :disabled="cart.submitting || switching" @click="customerOpen = true">
          <Icon name="person" :size="18" /><span>{{ cart.customer?.customer_name || cart.customer?.name || t('Assign or add customer') }}</span>
        </button>
        <button v-if="cart.customer" type="button" class="btn btn-outline btn-icon" :title="t('Remove customer')" :aria-label="t('Remove customer')" :disabled="cart.submitting || switching" @click="selectCustomer(null)"><Icon name="close" /></button>
        <CustomerDisplayQuickBar v-if="session.settings.enable_customer_display" inline :disabled="cart.submitting || switching" @settings="displayControlsOpen = true" />
      </div>
      <p v-if="customerNotice" class="muted small" role="status">{{ customerNotice }}</p>
      <p v-if="customerQuoteError" class="muted small" role="alert">{{ t('Could not confirm customer pricing. Go back to the sale and reopen payment to retry.') }}</p>
      <!-- A walk-in who wants to pay in another currency: switch the sale to
           it here, where the question is usually asked. -->
      <div v-if="canSwitchCurrency" class="sell-in">
        <span class="muted small">{{ t('Sell in') }}</span>
        <div class="segmented">
          <button
            v-for="code in currencyChoices"
            :key="code"
            class="seg-btn"
            :class="{ on: code === sale.currency }"
            :disabled="switching || cart.submitting"
            @click="switchCurrency(code)"
          >
            {{ code }}
          </button>
        </div>
      </div>

      <p v-if="displayPayment?.bankAccounts?.length" class="bank-display-hint"><Icon name="monitor" /> {{ t('Bank account details and QR are showing on the customer display.') }}</p>
      <div class="amount-due">
        <div class="due-label">{{ exchangeRefund > 0 ? t('To give back') : exchange && payable === 0 ? t('Even exchange') : remaining > 0 ? t('Remaining') : t('Change') }}</div>
        <div class="due-value" :class="{ change: remaining < 0 || exchangeRefund > 0 }">
          {{ exchangeRefund > 0 ? money(exchangeRefund, sale.currency) : remaining < 0 && sale.foreign && !changeInSale ? money(localChange, local) : money(remaining < 0 ? cashChange : remaining, sale.currency) }}
        </div>
        <!-- A sale in another currency: what is left in local money, and the
             change: in local money from the main drawer, or in the sale's own
             currency from its drawer when the shop gives change in it
             (esafepos.currency). -->
        <div v-if="sale.foreign" class="due-sub">
          <template v-if="remaining >= 0">= {{ money(fromSale(remaining, local), local) }}</template>
          <template v-else-if="changeInSale">{{ t('From the {currency} drawer', { currency: sale.currency }) }}</template>
          <template v-else>{{ t('{amount} given back in {currency}', { amount: money(-remaining, sale.currency), currency: local }) }}</template>
        </div>
        <div v-if="sale.foreign" class="rate-note">
          {{ t('Rate for this shift: {rate}', { rate: rateLine(sale.currency, sale.rate, local) }) }}
        </div>
      </div>

      <div v-if="remaining < 0 && !exchange && !sale.foreign && sale.currency === 'LKR'" class="change-points card">
        <label v-if="maxChangePoints > 0" class="change-points-choice">
          <input type="checkbox" v-model="saveChange" :disabled="cart.submitting" />
          <span>
            <strong>{{ t('Save {amount} as {points} points', { amount: money(maxChangePoints, sale.currency), points: maxChangePoints }) }}</strong>
            <span class="muted small">{{ t('1 LKR = 1 point. Use these points on a later sale.') }}</span>
          </span>
        </label>
        <p v-else class="muted small">{{ changePointsReason }}</p>
        <div v-if="savedChange > 0" class="change-points-result">
          <span>{{ t('Cash change to give') }}</span><strong>{{ money(cashChange, sale.currency) }}</strong>
        </div>
      </div>

      <div v-if="exchange" class="exchange-box card">
        <div class="ex-row">
          <span>{{ t('New items') }}</span>
          <strong>{{ money(total) }}</strong>
        </div>
        <div class="ex-row credit">
          <span>{{ t('Goods returned on {invoice}', { invoice: exchange.invoice }) }}</span>
          <strong>- {{ money(exchangeCredit) }}</strong>
        </div>
        <div class="ex-row net">
          <span>{{ exchangeRefund > 0 ? t('To give back') : t('To collect') }}</span>
          <strong>{{ money(exchangeRefund > 0 ? exchangeRefund : payable) }}</strong>
        </div>
        <div v-if="exchangeRefund > 0" class="ex-refund">
          <span class="muted small">{{ t('Give the difference back as') }}</span>
          <select v-model="refundMode">
            <option v-for="mode in refundModes" :key="mode" :value="mode">{{ mode }}</option>
          </select>
        </div>
      </div>

      <div v-if="wallet && (wallet.loyalty_points > 0 || wallet.store_credit > 0 || wallet.cashback > 0)" class="wallet card">
        <div v-if="wallet.loyalty_points > 0" class="wallet-row">
          <span><Icon name="star" /> {{ t('{points} loyalty points (worth {value})', { points: wallet.loyalty_points, value: money(wallet.loyalty_points * wallet.conversion_factor) }) }}</span>
          <span class="redeem">
            <input type="number" min="0" step="1" :max="maxRedeemablePoints" :aria-label="t('Loyalty points to use')" v-model.number="redeemPoints" />
            <button class="btn btn-outline" :disabled="maxRedeemablePoints <= 0" @click="redeemPoints = maxRedeemablePoints">{{ t('Use points') }}</button>
            <span class="muted">{{ t('pts = {value}', { value: money(loyaltyAmount) }) }}</span>
          </span>
        </div>
        <div v-if="wallet.store_credit > 0" class="wallet-row">
          <span>{{ t('Store credit available:') }} <strong>{{ money(wallet.store_credit) }}</strong></span>
          <button class="btn btn-outline" @click="addStoreCredit">{{ t('Use store credit') }}</button>
        </div>
        <div v-if="wallet.cashback > 0" class="wallet-row">
          <span>{{ t('Cashback available:') }} <strong>{{ money(wallet.cashback) }}</strong></span>
          <button class="btn btn-outline" @click="addCashback">{{ t('Use cashback') }}</button>
        </div>
      </div>

      <!-- A sale on account (esafepos.credit_sales, 0.60.0): what the customer
           does not pay now stays owed on their account. -->
      <div v-if="showOnAccount" class="on-account card" data-tour="pay-on-account">
        <div class="oa-row">
          <span class="oa-title"><Icon name="clock" /> {{ t('On account') }}</span>
          <span v-if="onAccount" class="muted small">
            {{ t('Owes {amount}', { amount: money(onAccount.owed, onAccount.currency) }) }}<template v-if="onAccount.held > 0">&nbsp;· {{ t('{amount} in holds and orders', { amount: money(onAccount.held, onAccount.currency) }) }}</template><template v-if="onAccount.available != null">&nbsp;· {{ t('{amount} left of the limit', { amount: money(onAccount.available, onAccount.currency) }) }}</template>
          </span>
        </div>
        <ProcessingProgress v-if="creditLoading" class="muted small" :label="t('Checking customer credit…')" />
        <template v-else-if="creditError">
          <p class="muted small oa-why" role="alert">{{ creditError }}</p>
          <button class="btn btn-outline" @click="loadQuote">{{ t('Retry') }}</button>
        </template>
        <p v-else-if="onAccount?.reason" class="muted small oa-why">{{ onAccount.reason }}</p>
        <button v-else-if="onAccount" class="btn btn-outline oa-btn" :disabled="onAccountRoom <= 0" @click="addOnAccount">
          {{ t('Put {amount} on account', { amount: money(onAccountRoom, sale.currency) }) }}
        </button>
      </div>

      <div v-if="!exchange || payable > 0" class="tender">
        <!-- Each amount is typed in the money actually handed over: dollars, or
             local cash and card. The till converts at the shift's rate. On a
             sale in the outlet's own money (0.61.2) the shop's other currencies
             too: their value is booked in the outlet's money. -->
        <div v-if="tenderChoices.length > 1" class="tender-ccy">
          <span class="muted small">{{ t('Amount in') }}</span>
          <div class="segmented">
            <button
              v-for="code in tenderChoices"
              :key="code"
              class="seg-btn"
              :class="{ on: code === typedIn }"
              @click="setTenderCurrency(code)"
            >
              {{ code }}
            </button>
          </div>
        </div>
        <div v-if="!sale.foreign && typedIn !== sale.currency" class="rate-note">
          {{ t('Rate for this shift: {rate}', { rate: rateLine(typedIn, unitRate(typedIn) / unitRate(sale.currency), sale.currency) }) }}
        </div>
        <input
          ref="amountInput"
          type="number"
          min="0"
          step="0.01"
          v-model.number="amount"
          @input="countingCash = false"
          class="tender-input"
          :aria-label="t('Payment amount')"
          @keydown.enter="payWithDefault"
        />
        <div class="quick-cash">
          <button v-for="(value, index) in quickAmounts" :key="value" class="btn btn-outline" @click="selectQuickAmount(value)">
            <span v-if="index === 0" class="quick-exact">{{ t('Exact') }}</span><span>{{ money(value, typedIn) }}</span>
          </button>
        </div>
        <div v-if="typedIn === 'LKR' && remaining > 0" class="cash-counter">
          <div class="cash-counter-heading">
            <span>{{ t('Count cash') }} <small>{{ t('First tap starts a new amount') }}</small></span>
            <button class="btn btn-ghost" @click="clearCashCount">{{ t('Clear') }}</button>
          </div>
          <div class="cash-denominations">
            <button v-for="value in lkrDenominations" :key="value" class="btn btn-outline" :aria-label="t('Add {amount} cash', { amount: money(value, typedIn) })" @click="countCash(value)">
              +{{ value.toLocaleString('en-LK') }}
            </button>
          </div>
          <div v-if="countingCash" class="cash-count-result" role="status">
            {{ t('Cash counted') }}: {{ money(amount, typedIn) }}
            <span v-if="countedChange > 0"> · {{ t('Change') }}: {{ money(countedChange, typedIn) }}</span>
          </div>
        </div>
      </div>

      <div v-if="!exchange || payable > 0" class="methods">
        <button
          v-for="mode in methodTiles"
          :key="mode.mode_of_payment"
          class="method card"
          :aria-label="mode.mode_of_payment"
          :class="{ branded: mode.brand, blocked: !!blockedModes[mode.mode_of_payment] }"
          :disabled="!!blockedModes[mode.mode_of_payment]"
          :title="blockedModes[mode.mode_of_payment] || ''"
          @click="addPayment(mode.mode_of_payment)"
        >
          <PaymentBrand :brand="mode.brand" :type="mode.type" :size="mode.brand ? 30 : 22" />
          <span v-if="!mode.brand">{{ mode.mode_of_payment }}</span>
          <span v-if="sale.foreign" class="mode-ccy">{{ mode.currency }}</span>
        </button>
        <button v-if="!session.offline && !sale.foreign" class="method card" @click="giftCardOpen = !giftCardOpen">
          <Icon class="method-icon" name="gift" :size="24" />
          {{ t('Gift Card') }}
        </button>
      </div>

      <div v-if="giftCardOpen" class="giftcard-box card">
        <div class="giftcard-row">
          <input
            v-model="giftCardNo"
            :placeholder="t('Scan or type gift card number')"
            @keydown.enter="checkGiftCard"
          />
          <button class="btn btn-outline" :disabled="!giftCardNo.trim() || giftCardChecking" @click="checkGiftCard">
            {{ giftCardChecking ? t('Checking…') : t('Check') }}
          </button>
        </div>
        <div v-if="giftCardInfo" class="giftcard-info">
          <span>
            {{ giftCardInfo.card_no }}, {{ t('balance') }} <strong>{{ money(giftCardInfo.balance) }}</strong>
            <span v-if="giftCardInfo.expiry_date" class="muted"> · {{ t('expires {date}', { date: giftCardInfo.expiry_date }) }}</span>
          </span>
          <button class="btn btn-primary" @click="applyGiftCard">
            {{ t('Apply {amount}', { amount: money(Math.min(giftCardInfo.balance, Math.max(remaining, 0))) }) }}
          </button>
        </div>
      </div>

      <div v-if="payments.length || loyaltyAmount > 0" class="splits card">
        <div v-if="loyaltyAmount > 0" class="split-row">
          <span>{{ t('Loyalty points ({count})', { count: redeemPoints }) }}</span>
          <span>{{ money(loyaltyAmount) }}</span>
          <button class="btn-ghost" @click="redeemPoints = 0"><Icon name="close" /></button>
        </div>
        <div v-for="(payment, i) in payments" :key="i" class="split-row">
          <span>{{ payment.mode_of_payment === session.creditMode ? t('On account') : payment.mode_of_payment }}<span v-if="payment.card_no" class="muted"> ({{ payment.card_no }})</span></span>
          <span class="split-amount">
            {{ money(payment.tender_amount, payment.tender_currency) }}
            <span v-if="payment.tender_currency !== sale.currency" class="muted small">
              = {{ money(payment.amount, sale.currency) }}
            </span>
            <span v-else-if="payment.typed_currency" class="muted small">
              = {{ money(payment.typed_amount, payment.typed_currency) }}
            </span>
          </span>
          <button class="btn-ghost" :aria-label="t('Remove {mode} payment', { mode: payment.mode_of_payment })" @click="payments.splice(i, 1)"><Icon name="close" /></button>
          <!-- Terminal / transfer reference, so a disputed card payment can be
               traced back later. Required when the shop configured it. -->
          <input
            v-if="refRule(payment.mode_of_payment)"
            v-model="payment.reference_no"
            class="split-ref"
            :class="{ missing: refRule(payment.mode_of_payment).require_reference && !(payment.reference_no || '').trim() }"
            :placeholder="refRule(payment.mode_of_payment).reference_label || t('Reference')"
          />
        </div>
      </div>

      <p v-if="cashbackEarn > 0" class="cashback-earn">
        <Icon name="gift" /> {{ t('This sale earns {amount} cashback', { amount: money(cashbackEarn) }) }}
      </p>

      <button
        class="btn btn-primary btn-lg complete"
        :disabled="!canComplete || cart.submitting || switching"
        @click="complete"
      >
        {{
          cart.submitting
            ? t('Processing…')
            : exchange
              ? exchangeRefund > 0
                ? t('Complete exchange, give back {amount}', { amount: money(exchangeRefund) })
                : t('Complete exchange {amount}', { amount: money(payable) })
              : t('Complete Sale {amount}', { amount: money(total, sale.currency) })
        }}
      </button>
      <!-- A sale in another currency is queued too, at the rate the shift
           fixed as it opened, for that currency's walk-in (cart._queueOffline). -->
      <p v-if="session.offline" class="muted offline-note">
        {{
          !sale.foreign
            ? t('Offline, this sale will be queued and synced automatically.')
            : cart.saleCurrency.blocked || !cart.saleCurrency.rate
              ? t('There is no exchange rate for this currency yet, so a sale in it needs a connection')
              : !cart.currencyWalkIn
                ? t("A customer billed in another currency needs a connection. Sell to that currency's walk-in instead")
                : t('Offline, this sale will be queued and synced automatically.')
        }}
      </p>
    </div>
    <CustomerModal v-if="customerOpen" select-only @selected="selectCustomer" @close="customerOpen = false" />
    <CustomerDisplayControls v-if="displayControlsOpen" @close="displayControlsOpen = false" />
    <!-- An exchange that gives money back, where the shop asks a supervisor
         to approve refunds (0.63.0, esafepos.refund_approval). -->
    <RefundApproval
      v-if="refundAsk && exchange"
      :amount="exchangeApproval.amount"
      :currency="exchangeApproval.currency"
      :invoice="exchange.invoice"
      :details="exchangeDetails"
      :reason="exchange.reason || ''"
      :customer="exchange.customer || null"
      :customer-name="exchange.customer_name || null"
      @approved="onRefundApproved"
      @close="refundAsk = false"
    />
  </dialog>
</template>

<script setup>
import ProcessingProgress from './ProcessingProgress.vue'
import Icon from './Icon.vue'
import CustomerModal from './CustomerModal.vue'
import CustomerDisplayQuickBar from './CustomerDisplayQuickBar.vue'
import CustomerDisplayControls from './CustomerDisplayControls.vue'
import PaymentBrand from './PaymentBrand.vue'
import RefundApproval from './RefundApproval.vue'
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watchEffect, watch } from 'vue'
import { cashSuggestions, lkrDenominations } from '../cashAmounts'
import { displayPayment, displayReceipt, receiptSnapshot } from '../customerDisplay'
import { bankAccounts } from '../bankDisplay'
import { call } from '../api'
import { useCartStore } from '../stores/cart'
import { useSessionStore } from '../stores/session'
import { money, rateLine } from '../format'
import { t } from '../i18n'

const emit = defineEmits(['close', 'done'])
const cart = useCartStore()
const session = useSessionStore()

const payments = ref([])
const amount = ref(0)
const countingCash = ref(false)
const redeemPoints = ref(0)
const saveChange = ref(false)
const amountInput = ref(null)
const paymentDialog = ref(null)
const customerOpen = ref(false)
const displayControlsOpen = ref(false)
const customerNotice = ref('')
const customerQuoteError = ref(false)
const giftCardOpen = ref(false)
const giftCardNo = ref('')
const giftCardInfo = ref(null)
const giftCardChecking = ref(false)

// What the sale is in (esafepos.currency). The server's quote has the final
// word (currency and the rate the shift sells at); until it answers, the
// cart's own estimate. `rate` turns the sale's currency into local money.
const quoted = ref(null)
const sale = computed(() => {
  if (quoted.value) return quoted.value
  const c = cart.saleCurrency
  const foreign = c.foreign && !c.blocked
  return {
    currency: foreign ? c.currency : session.multiCurrency?.outlet_currency || session.currency,
    rate: foreign ? c.rate : 1,
    foreign,
    change_currency: foreign ? c.row?.change_currency || null : null,
  }
})
// The money the main drawer holds.
const local = computed(() => session.localCurrency)
// The change of this sale comes back in the sale's own currency, from its
// drawer: the shop gives change in it (Settings, per currency), or the
// outlet's own change account is in it. Otherwise in local money.
const changeInSale = computed(() => sale.value.foreign && sale.value.change_currency === sale.value.currency)

// A sale in another currency takes no wallets: their ledgers are in the
// outlet's currency only.
const wallet = computed(() => (session.offline || sale.value.foreign ? null : cart.wallet))
const cashbackEarn = ref(0)

// A sale on account (esafepos.credit_sales, 0.60.0): the server's answer, fresh
// with each quote. Offered for a named customer, to whoever may sell on
// account, online, in the company's currency, never on an exchange. `reason`
// says why this customer may not (the server's words, in the till's language).
const creditFacts = ref(null)
const creditLoading = ref(false)
const creditError = ref('')
const creditContext = computed(() => Boolean(cart.customer?.name && !session.offline && !sale.value.foreign && !cart.exchange))
const showOnAccount = computed(() => creditContext.value && Boolean(
  onAccount.value || (session.settings?.credit_sales_enabled && (creditLoading.value || creditError.value))
))
const onAccount = computed(() => {
  const f = creditFacts.value
  if (!f || !f.enabled || !f.can_sell || !creditContext.value) {
    return null
  }
  return f
})
// What may still go on account here: the rest to pay, within what the limit
// leaves (less what this screen already put on account).
const onAccountRoom = computed(() => {
  const f = onAccount.value
  if (!f || f.reason || creditLoading.value || creditError.value || serverTotal.value == null) return 0
  const due = Math.max(remaining.value, 0)
  if (f.available == null) return round2(due)
  const used = payments.value.filter((p) => p.mode_of_payment === session.creditMode).reduce((sum, p) => sum + p.amount, 0)
  return round2(Math.max(Math.min(due, f.available - used), 0))
})

// Amount to collect. Authoritative from the SERVER (same math as submit), so the
// till charges exactly what the posted invoice shows, no phantom rounding
// "change" on VAT-inclusive promo lines. Falls back to the client cart total
// offline or until the quote returns.
const serverTotal = ref(null)
const total = computed(() => (serverTotal.value != null ? serverTotal.value : cart.inSale(cart.total)))

const loyaltyAmount = computed(() => {
  if (!wallet.value || redeemPoints.value <= 0) return 0
  const points = Math.min(Math.max(Math.floor(Number(redeemPoints.value) || 0), 0), maxRedeemablePoints.value)
  return round2(points * wallet.value.conversion_factor)
})

const maxRedeemablePoints = computed(() => {
  if (!wallet.value?.conversion_factor || wallet.value.loyalty_redemption_enabled === false) return 0
  return Math.min(
    wallet.value.loyalty_points,
    Math.floor(total.value / wallet.value.conversion_factor)
  )
})

// Exchange: the goods coming back pay for the new ones, so only the difference
// is collected here (or handed back, when the new items are cheaper).
const exchange = computed(() => cart.exchange)
const exchangeCredit = ref(0)
const exchangeRefund = ref(0)
const refundModes = ref([])
const refundMode = ref(null)
const payable = computed(() => round2(Math.max(total.value - exchangeCredit.value, 0)))

// Every payment row carries `amount` in the SALE's currency (what the server
// posts) and what the tender really took, in its own money, for the screen.
const paid = computed(() => payments.value.reduce((sum, p) => sum + p.amount, 0))
const remaining = computed(() => round2(payable.value - paid.value - loyaltyAmount.value))
const maxChangePoints = computed(() => {
  if (!cart.customer?.name || !wallet.value?.change_to_loyalty?.enabled || exchange.value ||
      session.offline || sale.value.foreign || sale.value.currency !== 'LKR' ||
      payments.value.some((p) => p.mode_of_payment === session.creditMode)) return 0
  const cash = payments.value.filter((p) => session.paymentModes.some((m) =>
    m.mode_of_payment === p.mode_of_payment && m.type === 'Cash')).reduce((sum, p) => sum + p.amount, 0)
  return Math.max(Math.floor(Math.min(round2(-remaining.value), round2(cash))), 0)
})
const savedChange = computed(() => saveChange.value ? maxChangePoints.value : 0)
const cashChange = computed(() => round2(Math.max(-remaining.value - savedChange.value, 0)))
const changePointsReason = computed(() => {
  if (session.offline) return t('Reconnect to save change as loyalty points.')
  if (!cart.customer?.name) return t('Select a customer on the sale to save this change as points.')
  if (wallet.value?.change_to_loyalty?.reason) return wallet.value.change_to_loyalty.reason
  if (!wallet.value?.loyalty_program) return t('No active default loyalty program is available for this company. Ask a manager to check loyalty setup.')
  return t('Only whole LKR cash change can be saved as points.')
})
watchEffect(() => {
  if (!maxChangePoints.value) saveChange.value = false
  const points = Math.min(Math.max(Math.floor(Number(redeemPoints.value) || 0), 0), maxRedeemablePoints.value)
  if (redeemPoints.value !== points) redeemPoints.value = points
})

// The change in local money, as ERPNext books it: the tenders' local value
// less the sale's. The screen shows it unless the change is given in the
// sale's own currency (changeInSale).
const localChange = computed(() => {
  if (remaining.value >= 0) return 0
  const rate = sale.value.rate || 1
  const paidLocal = payments.value.reduce((sum, p) => sum + round2(p.amount * rate), 0)
  return round2(paidLocal - round2(payable.value * rate))
})

watchEffect(() => {
  if (!session.settings?.enable_customer_display) { displayPayment.value = null; return }
  const currency = sale.value.currency
  const selected = payments.value.at(-1)
  const config = session.settings.bank_transfer_display
  const selectedCurrency = selected?.tender_currency || currency
  const selectedAccounts = bankAccounts({ ...config, trigger: 'bank' }, session.posProfile, selectedCurrency, selected?.mode_of_payment || '')
  const bankCurrency = selectedAccounts.length ? selectedCurrency : currency
  const accounts = selectedAccounts.length ? selectedAccounts
    : bankAccounts(config, session.posProfile, bankCurrency, selected?.mode_of_payment || '')
  // Adding a tender reduces `remaining` to zero before money has been sent.
  // Show the whole amount allocated to this method, in its receiving currency.
  const bankAmount = selected && selectedAccounts.length
    ? payments.value.filter(payment => payment.mode_of_payment === selected.mode_of_payment && payment.tender_currency === bankCurrency)
      .reduce((sum, payment) => sum + payment.tender_amount, 0)
    : Math.max(remaining.value, 0)
  displayPayment.value = {
    bankAccounts: accounts,
    bankAmount: accounts.length ? money(round2(bankAmount), bankCurrency) : '',
    total: money(total.value, currency),
    paid: money(paid.value, currency),
    due: remaining.value > 0 ? money(remaining.value, currency) : '',
    change: remaining.value < 0 ? (changeInSale.value
      ? money(cashChange.value, currency) : money(sale.value.foreign ? localChange.value : cashChange.value, local.value)) : '',
    savedChangePoints: savedChange.value,
    redeemed: loyaltyAmount.value ? money(loyaltyAmount.value, currency) : '',
    exchangeCredit: exchangeCredit.value ? money(exchangeCredit.value, currency) : '',
    cashback: cashbackEarn.value > 0 ? money(cashbackEarn.value, local.value) : '',
    payments: payments.value.map((payment) => ({
      label: payment.mode_of_payment,
      amount: payment.tender_currency && payment.tender_amount != null
        ? money(payment.tender_amount, payment.tender_currency) : money(payment.amount, currency),
    })),
  }
})
onBeforeUnmount(() => { displayPayment.value = null; paymentDialog.value?.close() })

function closePayment() {
  if (customerOpen.value) { customerOpen.value = false; return }
  if (!cart.submitting && !switching.value && !refundAsk.value && !customerOpen.value && !displayControlsOpen.value) emit('close')
}

const canComplete = computed(() => {
  if (switching.value || customerOpen.value || displayControlsOpen.value || customerQuoteError.value) return false
  if (!referencesOk.value) return false
  if (exchange.value) {
    if (!cart.lines.length) return false
    if (exchangeRefund.value > 0 && !refundMode.value) return false
    return paid.value + loyaltyAmount.value >= payable.value - 0.005
  }
  return (
    (payments.value.length || loyaltyAmount.value > 0) &&
    paid.value + loyaltyAmount.value >= total.value - 0.005
  )
})

// --- currencies -------------------------------------------------------------
function modeCurrency(mode) {
  const found = (session.paymentModes || []).find((m) => m.mode_of_payment === mode)
  return found?.account_currency || local.value
}

// What one unit of `code` is worth in the company's money at this shift's rate
// (0 when the till has no rate for it).
function unitRate(code) {
  const mc = session.multiCurrency || {}
  if (code === local.value) return 1
  if (code === (mc.outlet_currency || session.currency)) return mc.outlet_rate || 0
  return (session.saleCurrencies.find((c) => c.currency === code) || {}).rate || 0
}

// Money typed in `code`, in the sale's currency, and back. A sale in another
// currency meets only its own money and the local one. A sale in the outlet's
// money may meet any currency the shop sells in (0.61.2), at the shift's rates.
function toSale(value, code) {
  if (code === sale.value.currency) return round2(value)
  if (sale.value.foreign) return round2(value / (sale.value.rate || 1))
  const from = unitRate(code)
  const to = unitRate(sale.value.currency)
  return from && to ? round2((value * from) / to) : round2(value)
}
function fromSale(value, code) {
  if (code === sale.value.currency) return round2(value)
  if (sale.value.foreign) return round2(value * (sale.value.rate || 1))
  const from = unitRate(sale.value.currency)
  const to = unitRate(code)
  return from && to ? round2((value * from) / to) : round2(value)
}

const tenderCurrency = ref(null)
// The shop's other currencies on a sale in the outlet's money: ZWG cash taken
// on a dollar sale, booked at its dollar value (the Zimbabwe shop, 2026-10-07).
const otherCodes = computed(() => {
  if (sale.value.foreign || !unitRate(sale.value.currency)) return []
  return session.saleCurrencies.map((c) => c.currency).filter((c) => c !== sale.value.currency)
})
const tenderChoices = computed(() =>
  sale.value.foreign ? [...new Set([sale.value.currency, local.value])] : [sale.value.currency, ...otherCodes.value]
)
const typedIn = computed(() =>
  tenderCurrency.value && tenderChoices.value.includes(tenderCurrency.value) ? tenderCurrency.value : sale.value.currency
)

function setTenderCurrency(code) {
  tenderCurrency.value = code
  refillAmount()
}

// The rest still to pay, in the money the cashier is typing.
function refillAmount() {
  countingCash.value = false
  amount.value = Math.max(fromSale(payable.value - paid.value - loyaltyAmount.value, typedIn.value), 0)
}

const canSwitchCurrency = computed(
  () => !cart.exchange && cart.currencySwitchable && session.saleCurrencies.length > 0
)
const currencyChoices = computed(() => [
  session.multiCurrency?.outlet_currency || session.currency,
  ...session.saleCurrencies.map((c) => c.currency),
])
const switching = ref(true)

async function selectCustomer(customer) {
  if (switching.value || cart.submitting) return
  customerOpen.value = false
  if ((customer?.name || null) === (cart.customer?.name || null)) return
  switching.value = true
  customerQuoteError.value = false
  customerNotice.value = ''
  const before = sale.value.currency
  try {
    await cart.setCustomer(customer)
    redeemPoints.value = 0
    saveChange.value = false
    creditFacts.value = null
    serverTotal.value = null
    quoted.value = null
    giftCardOpen.value = false
    giftCardInfo.value = null
    if (cart.saleCurrency.currency !== before) {
      payments.value = []
      tenderCurrency.value = null
    } else {
      payments.value = payments.value.filter(row => ![session.storeCreditMode, session.cashbackMode, session.creditMode].includes(row.mode_of_payment))
    }
    if (cart.exchange) {
      cart.exchange.refundApproval = null
      if (await loadExchange() === false) customerQuoteError.value = true
    } else {
      await loadQuote()
      if (!session.offline && cart.quoteError) customerQuoteError.value = true
    }
    refillAmount()
    if (cart.exchange) amount.value = Math.max(fromSale(payable.value - paid.value - loyaltyAmount.value, typedIn.value), 0)
    customerNotice.value = t('Customer updated. Review the total and payment amounts before completing the sale.')
  } catch (e) {
    customerQuoteError.value = true
    session.notify(e.message, true)
  } finally {
    switching.value = false
    await nextTick()
    amountInput.value?.focus()
    amountInput.value?.select()
  }
}

async function switchCurrency(code) {
  if (switching.value || code === sale.value.currency) return
  switching.value = true
  try {
    await cart.setSaleCurrency(code)
    payments.value = []
    redeemPoints.value = 0
    saveChange.value = false
    tenderCurrency.value = null
    giftCardOpen.value = false
    await loadQuote()
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    switching.value = false
  }
}

// A tender ERPNext accepts for this sale at the close: one whose account is in
// the company currency or in the sale's own (esafepos.currency). So a dollar
// drawer is offered on a dollar sale only.
const visibleModes = computed(() =>
  session.paymentModes.filter((m) => {
    if (
      m.mode_of_payment === session.storeCreditMode ||
      m.mode_of_payment === session.cashbackMode ||
      m.mode_of_payment === session.giftCardMode ||
      m.mode_of_payment === session.creditMode
    ) {
      return false
    }
    const code = m.account_currency || local.value
    return code === local.value || code === sale.value.currency
  })
)

// Detect the card scheme / wallet from the Mode of Payment name so the tile
// can show its real logo. Returns '' for plain methods (Cash, Bank Transfer…),
// which then fall back to a generic line icon.
function brandKey(name) {
  const n = (name || '').toLowerCase().replace(/[^a-z]/g, '')
  if (!n) return ''
  if (n.includes('mastercard') || n.includes('master') || n === 'mc') return 'mastercard'
  if (n.includes('visa')) return 'visa'
  if (n.includes('mada')) return 'mada'
  if (n.includes('americanexpress') || n.includes('amex')) return 'amex'
  if (n.includes('tamara')) return 'tamara'
  if (n.includes('tabby')) return 'tabby'
  if (n.includes('stcpay') || n.includes('stc')) return 'stcpay'
  if (n.includes('applepay') || n.includes('apple')) return 'applepay'
  return ''
}

const methodTiles = computed(() =>
  visibleModes.value.map((m) => ({
    ...m,
    brand: brandKey(m.mode_of_payment),
    currency: m.account_currency || local.value,
  }))
)

const quickAmounts = computed(() => cashSuggestions(Math.max(fromSale(remaining.value, typedIn.value), 0), typedIn.value))
const countedChange = computed(() => round2(Math.max(Number(amount.value) - fromSale(Math.max(remaining.value, 0), typedIn.value), 0)))
watch([typedIn, remaining], () => { countingCash.value = false })
function selectQuickAmount(value) {
  countingCash.value = false
  amount.value = value
}
function clearCashCount() {
  amount.value = 0
  countingCash.value = true
}
function countCash(value) {
  amount.value = round2((countingCash.value ? Number(amount.value) || 0 : 0) + value)
  countingCash.value = true
}

onMounted(async () => {
  paymentDialog.value?.showModal()
  amount.value = round2(Math.max(cart.inSale(cart.total), 0))
  amountInput.value?.focus()
  amountInput.value?.select()
  try {
    if (cart.exchange) await loadExchange()
    else await loadQuote()
  } finally {
    switching.value = false
    await nextTick()
    amountInput.value?.focus()
    amountInput.value?.select()
  }
})

// Pull the authoritative payable from the server (same math as submit). If it
// differs from the client total by a rounding halfcent, snap the suggested
// amount to it, but only while nothing has been entered yet. The same quote
// carries the sale's currency and rate, the cashback this sale will earn and
// the tenders this basket may not be paid with, so opening this screen costs
// one request, not two. The cart usually has the answer waiting already (it
// quotes ahead).
async function loadQuote() {
  creditError.value = ''
  creditLoading.value = creditContext.value
  // Eligibility must not disappear because a pricing quote omitted credit facts
  // or the page bootstrapped before account selling was enabled elsewhere.
  const creditRequest = creditContext.value
    ? call('esafepos.api.credit.checkout_credit', { pos_profile: session.posProfile, customer: cart.customer.name })
      .then((facts) => ({ facts }), (error) => ({ error }))
    : Promise.resolve({ facts: null })
  const q = await cart.quote({ fresh: creditContext.value || Boolean(session.settings?.credit_sales_enabled) })
  if (q && typeof q.payable === 'number') {
    serverTotal.value = q.payable
    quoted.value = q.currency
      ? { currency: q.currency, rate: q.rate || 1, foreign: Boolean(q.foreign), change_currency: q.change_currency || null }
      : null
    if (!payments.value.length) refillAmount()
  } else {
    serverTotal.value = null
    quoted.value = null
  }
  cashbackEarn.value = q && typeof q.cashback_earn === 'number' ? q.cashback_earn : 0
  const creditResult = await creditRequest
  creditFacts.value = creditResult.facts || q?.on_account || null
  if (creditContext.value) {
    if (serverTotal.value == null) creditError.value = cart.quoteError || t('Could not confirm the sale total. Please retry.')
    else if (!creditFacts.value && creditResult.error) creditError.value = creditResult.error.message
  }
  creditLoading.value = false
  if (q && q.blocked_modes) blockedModes.value = q.blocked_modes
  else loadBlockedModes() // quote failed (offline), ask on its own
}

const blockedModes = ref({})

function refRule(mode) {
  const m = (session.paymentModes || []).find((x) => x.mode_of_payment === mode)
  if (!m) return null
  return m.require_reference || m.reference_label ? m : null
}

// Every required reference must be filled before the sale can complete.
const referencesOk = computed(() =>
  payments.value.every((p) => {
    const rule = refRule(p.mode_of_payment)
    return !rule || !rule.require_reference || (p.reference_no || '').trim()
  })
)

async function loadBlockedModes() {
  if (session.offline) return
  try {
    blockedModes.value = await call('esafepos.api.catalog.blocked_payment_modes', {
      pos_profile: session.posProfile,
      item_codes: JSON.stringify(cart.lines.map((l) => l.item_code)),
    })
  } catch {
    blockedModes.value = {}
  }
}

// A payment row: `amount` in the sale's currency, plus what the tender took in
// its own money (the same figure on a sale in the outlet's currency).
function pushPayment(mode, saleAmount, extra = {}) {
  payments.value.push({
    mode_of_payment: mode,
    amount: saleAmount,
    tender_currency: sale.value.currency,
    tender_amount: saleAmount,
    ...extra,
  })
}

function addPayment(mode) {
  if (switching.value || cart.submitting || customerOpen.value || displayControlsOpen.value) return
  if (blockedModes.value[mode]) {
    session.notify(
      t("{mode} can't be used for this sale ({why}).", {
        mode,
        why: blockedModes.value[mode],
      }),
      true
    )
    return
  }
  const typed = round2(Number(amount.value) || 0)
  if (typed <= 0) return
  const code = typedIn.value
  const value = toSale(typed, code)
  const isCash = session.paymentModes.find((m) => m.mode_of_payment === mode)?.type === 'Cash'
  // Only cash can over-tender (change is given back)
  const capped = isCash ? value : Math.min(value, Math.max(remaining.value, 0))
  if (capped <= 0) return
  // What the tender took in its own money: exactly what was typed when it was
  // typed in that money, else the sale amount at the shift's rate.
  const modeCode = sale.value.foreign ? modeCurrency(mode) : sale.value.currency
  const tenderAmount = capped === value && modeCode === code ? typed : fromSale(capped, modeCode)
  const extra = { tender_currency: modeCode, tender_amount: tenderAmount }
  // Typed in another currency on a sale in the outlet's money: keep what was
  // handed over, so the row says what it is worth (the server books the amount).
  if (!sale.value.foreign && code !== sale.value.currency) {
    extra.typed_currency = code
    extra.typed_amount = capped === value ? typed : fromSale(capped, code)
  }
  pushPayment(mode, capped, extra)
  refillAmount()
}

function addStoreCredit() {
  const used = payments.value
    .filter((p) => p.mode_of_payment === session.storeCreditMode)
    .reduce((sum, p) => sum + p.amount, 0)
  const available = round2((wallet.value?.store_credit || 0) - used)
  const capped = round2(Math.min(available, Math.max(remaining.value, 0)))
  if (capped <= 0) return
  pushPayment(session.storeCreditMode, capped)
  refillAmount()
}

function addCashback() {
  const used = payments.value
    .filter((p) => p.mode_of_payment === session.cashbackMode)
    .reduce((sum, p) => sum + p.amount, 0)
  const available = round2((wallet.value?.cashback || 0) - used)
  const capped = round2(Math.min(available, Math.max(remaining.value, 0)))
  if (capped <= 0) return
  pushPayment(session.cashbackMode, capped)
  refillAmount()
}

function addOnAccount() {
  const take = onAccountRoom.value
  if (take <= 0) return
  pushPayment(session.creditMode, take)
  refillAmount()
}

function payWithDefault() {
  const modes = visibleModes.value
  const def = modes.find((m) => m.default) || modes[0]
  if (def) addPayment(def.mode_of_payment)
}

async function checkGiftCard() {
  if (!giftCardNo.value.trim() || giftCardChecking.value) return
  giftCardChecking.value = true
  giftCardInfo.value = null
  try {
    const info = await call('esafepos.api.sales.gift_card_info', {
      card_no: giftCardNo.value,
      pos_profile: session.posProfile,
    })
    // Issued by a company whose balances this outlet does not take
    // (separate per company, or another currency).
    if (info.usable_here === 0) {
      session.notify(t('Gift card {card} was issued by {company} and is used at its outlets only.', { card: info.card_no, company: info.company }), true)
      return
    }
    if (info.status !== 'Active') {
      session.notify(t('Gift card {card} is {status}', { card: info.card_no, status: info.status }), true)
      return
    }
    const used = payments.value
      .filter((p) => p.card_no === info.card_no)
      .reduce((sum, p) => sum + p.amount, 0)
    info.balance = round2(info.balance - used)
    if (info.balance <= 0) {
      session.notify(t('This gift card is already fully applied to this sale'), true)
      return
    }
    giftCardInfo.value = info
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    giftCardChecking.value = false
  }
}

function applyGiftCard() {
  const info = giftCardInfo.value
  const capped = round2(Math.min(info.balance, Math.max(remaining.value, 0)))
  if (capped <= 0) return
  pushPayment(session.giftCardMode, capped, { card_no: info.card_no })
  giftCardInfo.value = null
  giftCardNo.value = ''
  giftCardOpen.value = false
  refillAmount()
}

// Both sides valued by the server, with the same code that will post them, so
// the figure on screen is the one that settles.
async function loadExchange() {
  try {
    // Quoted from the SAME payload that will post, so the figure on screen and
    // the figure that settles cannot drift apart.
    const q = await call('esafepos.api.exchanges.quote_exchange', {
      payload: {
        ...cart._basePayload(),
        original_invoice: cart.exchange.invoice,
        return_items: cart.exchange.items,
        serials: cart.exchange.serials,
      },
    })
    serverTotal.value = q.new_total
    exchangeCredit.value = q.returned_value
    exchangeRefund.value = q.refund
    // A new quote is a new amount: an approval given for the old one is gone.
    exchangeApproval.value = q.refund_approval || null
    cart.exchange.refundApproval = null
    refundModes.value = q.allowed_refund_modes || []
    refundMode.value = refundModes.value.includes('Cash') ? 'Cash' : refundModes.value[0] || null
    amount.value = round2(Math.max(q.due, 0))
    return true
  } catch (e) {
    session.notify(e.message, true)
    return false
  }
}

// The money an exchange gives back, approved by a supervisor where the shop
// asks for it: the server's quote says so (exchanges.quote_exchange).
const exchangeApproval = ref(null)
const refundAsk = ref(false)
const exchangeDetails = computed(() =>
  Object.entries(cart.exchange?.items || {})
    .map(([code, qty]) => qty + ' x ' + code)
    .join(String.fromCharCode(10))
)
function onRefundApproved(data) {
  cart.exchange.refundApproval = data
  refundAsk.value = false
  complete()
}

async function complete() {
  if (!canComplete.value || cart.submitting || switching.value) return
  if (cart.exchange && exchangeApproval.value?.needs_approval && !cart.exchange.refundApproval) {
    refundAsk.value = true
    return
  }
  try {
    const itemImages = Object.fromEntries(cart.lines.map((line) => [line.item_code, line.image]))
    const itemGroups = Object.fromEntries(cart.lines.map((line) => [line.item_code, line.item_group]))
    const giftCards = payments.value
      .filter((p) => p.card_no)
      .map((p) => ({ card_no: p.card_no, amount: p.amount }))
    if (cart.exchange) {
      const result = await cart.submitExchange(
        payments.value,
        refundMode.value,
        redeemPoints.value,
        giftCards
      )
      session.notify(t('Exchange completed'))
      if (result.sale && session.settings?.enable_customer_display) {
        displayReceipt.value = receiptSnapshot(result.sale, itemImages, itemGroups)
      }
      emit('done', result.sale)
      return
    }
    const receipt = await cart.submit(payments.value, redeemPoints.value, giftCards, savedChange.value)
    session.notify(receipt.offline ? t('Sale queued (offline)') : t('Sale completed'))
    if (session.settings?.enable_customer_display) displayReceipt.value = receiptSnapshot(receipt, itemImages, itemGroups)
    emit('done', receipt)
  } catch (e) {
    session.notify(e.message, true)
  }
}

function round2(n) {
  return Math.round((n + Number.EPSILON) * 100) / 100
}
</script>

<style scoped>
.bank-display-hint { display: flex; align-items: center; gap: 8px; margin: 0 0 14px; padding: 12px; border-radius: var(--radius); color: var(--brand-dark); background: var(--surface-2); font-size: 13px; }
.change-points { padding: 16px; }
.change-points-choice { display: flex; align-items: center; gap: 12px; cursor: pointer; }
.change-points-choice input { width: 22px; height: 22px; flex: 0 0 auto; accent-color: var(--brand); }
.change-points-choice span span { display: block; margin-top: 4px; }
.change-points p { margin: 0; }
.change-points-result { display: flex; justify-content: space-between; gap: 12px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); }
.method.blocked { opacity: 0.4; cursor: not-allowed; }
.split-ref {
  grid-column: 1 / -1;
  margin-top: 4px;
  padding: 6px 9px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font: inherit;
  font-size: 12.5px;
  width: 100%;
}
.split-ref.missing { border-color: var(--red, #e23030); background: rgba(226, 48, 48, 0.06); }
.payment-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 16px; }
.payment-customer { min-width: 0; max-width: 100%; gap: 8px; }
.payment-customer span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pay-overlay {
  width: min(720px, calc(100% - 32px));
  max-width: none;
  max-height: calc(100dvh - 48px);
  margin: auto;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  background: var(--page-bg);
  color: var(--text);
  box-shadow: var(--shadow-md);
  overflow: hidden;
  flex-direction: column;
}
.pay-overlay[open] { display: flex; }
.pay-progress { margin: 12px 18px 0; flex-shrink: 0; }
.pay-overlay::backdrop { background: color-mix(in srgb, var(--text) 38%, transparent); }
.pay-header {
  min-height: 52px;
  flex-shrink: 0;
  background: var(--topbar-bg);
  color: #fff;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  padding: 0 18px;
}
.back { color: var(--on-pos-blue-muted); font-size: 14px; justify-self: start; }
.back:hover { color: #fff; }
.pay-title { margin: 0; font-weight: 700; font-size: 16px; }
.pay-body {
  min-height: 0;
  overflow-y: auto;
  width: 100%;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.sell-in,
.tender-ccy {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}
.segmented {
  display: inline-flex;
  gap: 4px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 4px;
}
.seg-btn {
  border-radius: calc(var(--radius) - 2px);
  padding: 7px 18px;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-muted);
}
.seg-btn:hover:not(:disabled) { color: var(--text); }
.seg-btn.on { background: var(--brand); color: #fff; }
.seg-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.amount-due { text-align: center; }
.due-label {
  text-transform: uppercase;
  letter-spacing: 0.08em;
  font-size: 12px;
  font-weight: 700;
  color: var(--text-muted);
}
.due-value { font-size: clamp(32px, 6vw, 48px); font-weight: 800; overflow-wrap: anywhere; }
.due-value.change { color: var(--brand); }
.due-sub { font-size: 17px; font-weight: 700; color: var(--text-muted); }
.rate-note { margin-top: 4px; font-size: 12px; color: var(--text-muted); }
.exchange-box { padding: 12px 16px; margin-bottom: 12px; }
.ex-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 6px 0;
  font-size: 14px;
}
.ex-row > span { min-width: 0; overflow-wrap: anywhere; }
.ex-row > strong { flex: none; white-space: nowrap; }
.ex-row.credit { color: var(--pos); }
.ex-row.net {
  border-top: 1px solid var(--border);
  margin-top: 4px;
  padding-top: 10px;
  font-size: 16px;
}
.ex-refund {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
}
.ex-refund select { padding: 6px 9px; border: 1px solid var(--border); border-radius: 8px; font: inherit; }

.on-account { padding: 12px 16px; display: flex; flex-direction: column; gap: 8px; }
.oa-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.oa-title { display: inline-flex; align-items: center; gap: 6px; font-weight: 700; }
.oa-why { margin: 0; }
.oa-btn { align-self: flex-start; }
.wallet { padding: 6px 16px; }
.wallet-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
}
.wallet-row:last-child { border-bottom: none; }
.cashback-earn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(19, 167, 149, 0.1);
  color: var(--brand-dark);
  font-weight: 700;
  font-size: 14px;
}
.redeem { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.redeem input { width: 90px; text-align: center; padding: 7px 8px; }
.tender { display: flex; flex-direction: column; gap: 10px; }
.tender-input {
  font-size: 26px;
  text-align: center;
  padding: 14px;
  font-weight: 700;
}
.quick-cash { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }
.quick-cash > button { flex: 1 1 140px; min-height: 44px; flex-direction: column; gap: 2px; }
.quick-exact { font-size: 11px; color: var(--text-muted); }
.cash-counter { border-top: 1px solid var(--border); padding-top: 8px; }
.cash-counter-heading { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; font-weight: 700; }
.cash-counter-heading small { display: block; color: var(--text-muted); font-size: 12px; font-weight: 400; }
.cash-counter-heading .btn { min-height: 44px; }
.cash-denominations { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; }
.cash-denominations .btn { min-width: 0; min-height: 44px; padding: 8px 4px; font-variant-numeric: tabular-nums; }
.cash-count-result { padding-top: 8px; font-size: 13px; font-weight: 700; color: var(--brand-dark); }
@media (max-width: 480px) {
  .cash-denominations { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .quick-cash > button { flex-basis: 120px; }
}
.methods {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 10px;
}
.method {
  padding: 18px 14px;
  font-weight: 700;
  font-size: 15px;
  display: flex;
  align-items: center;
  gap: 10px;
  border: 1px solid var(--border);
  position: relative;
}
.method:hover { border-color: var(--brand); }
.method.branded { justify-content: center; padding: 16px 14px; }
.method-icon { font-size: 20px; }
.mode-ccy {
  position: absolute;
  top: 6px;
  inset-inline-end: 8px;
  font-size: 10.5px;
  font-weight: 800;
  color: var(--brand-dark);
  background: rgba(19, 167, 149, 0.1);
  border-radius: 999px;
  padding: 1px 7px;
}
.giftcard-box { padding: 12px 16px; }
.giftcard-row { display: flex; gap: 8px; }
.giftcard-row input { flex: 1; text-transform: uppercase; }
.giftcard-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  font-size: 13.5px;
}
.splits { padding: 6px 16px; }
.split-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 9px 0;
  border-bottom: 1px solid var(--border);
  font-weight: 600;
  flex-wrap: wrap;
}
.split-row:last-child { border-bottom: none; }
.split-row span:first-child { flex: 1; }
.split-amount { display: inline-flex; align-items: baseline; gap: 6px; }
.small { font-size: 12px; }
.complete { margin-top: 6px; }
.offline-note { text-align: center; margin: 0; }
@media (max-width: 600px) {
  .pay-overlay { width: calc(100% - 24px); max-height: calc(100dvh - 32px); }
  .pay-header { padding: 0 12px; grid-template-columns: auto 1fr; gap: 12px; }
  .pay-header > div:last-child { display: none; }
  .pay-title { text-align: end; font-size: 15px; }
  .pay-body { padding: 16px; gap: 14px; }
  .methods { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .method { min-width: 0; padding: 14px 10px; font-size: 13px; gap: 8px; }
  .giftcard-row, .giftcard-info { flex-wrap: wrap; }
  .giftcard-row input { min-width: 0; }
  .split-amount { flex-wrap: wrap; justify-content: flex-end; }
}
</style>
