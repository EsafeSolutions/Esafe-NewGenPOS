<!-- Receipt workspace keeps the unscaled print source separate from its fitted preview. -->
<template>
  <div v-if="!deleteSaleOpen && !greetingOpen" class="modal-backdrop" @click.self="dismissReceipt">
    <div class="modal receipt-workspace" role="dialog" aria-modal="true" aria-labelledby="receipt-workspace-title">
      <header class="modal-header"><div><strong id="receipt-workspace-title">{{ t(receipt.is_return ? 'Refund complete' : 'Sale complete') }}</strong><small>{{ receipt.name }}</small></div><button v-if="!canThankCustomer" class="btn-ghost" :aria-label="t('Close receipt')" @click="dismissReceipt"><Icon name="close" /></button></header>
      <div class="receipt-workspace-body">
        <section class="receipt-pane" :aria-label="t('Receipt preview')">
          <div class="receipt-notices">        <div v-if="session.permissions.settings && receipt.offline && receipt.is_return" class="offline-banner">
          {{ t('Refund {amount} to the customer. This refund is saved on the till and will sync automatically.', { amount: money(Math.abs(receipt.grand_total), receipt.currency) }) }}
        </div>
        <div v-else-if="session.permissions.settings && receipt.offline" class="offline-banner">
          {{ t('Saved on this till. It will sync automatically.') }}
        </div>
        <div v-if="receipt.change_amount > 0" class="change-banner">
          {{ t('Change due:') }}
          <strong>{{
            receipt.base_change_amount != null && receipt.company_currency && receipt.currency !== receipt.company_currency
              && receipt.change_currency !== receipt.currency
              ? money(receipt.base_change_amount, receipt.company_currency)
              : money(receipt.change_amount, receipt.currency)
          }}</strong>
        </div>
        <div v-if="canThankCustomer" class="handover-note">
          <p v-if="Number(receipt.loyalty_change_points) > 0"><Icon name="star" /> {{ t('{points} points saved from your change', { points: receipt.loyalty_change_points }) }}</p>
          <p>{{ Number(receipt.change_amount) > 0
            ? t('Hand over the change and receipt, then select Change handed over to thank the customer.')
            : t('Hand over the receipt, then select Thank customer to finish the sale.') }}</p>
        </div>
        <div v-if="receipt.gift_card_no" class="giftcard-banner">
          <Icon name="gift" /> {{ t('Gift card') }} <strong>{{ receipt.gift_card_no }}</strong>,
          {{ t('balance') }} {{ money(receipt.gift_card_balance) }}<span v-if="receipt.gift_card_expiry"> · {{ t('expires') }} {{ receipt.gift_card_expiry }}</span>
        </div>

        <!-- A return posts in the company that made the sale, so another
             company's outlet cannot take it back: say so now, not after the
             cashier has picked the items. -->
        <div v-if="otherCompany && !receipt.is_return" class="company-note">
          {{ t('Sold by {company}. It can be returned or exchanged at one of its outlets.', { company: receipt.company }) }}
        </div>
</div>
          <div class="receipt-printer" :class="{ 'printer-active': printAnimating }"><span class="printer-slot"/><span class="printer-light"/>{{ t(printAnimating ? 'Printing receipt…' : 'Receipt ready') }}</div>
          <div ref="previewCanvas" class="receipt-canvas" :class="{ 'paper-feeding': printAnimating }">
            <div ref="previewPaper" class="receipt-paper" :style="{transform:'translateX(-50%) scale('+previewScale+')'}"><ReceiptView :receipt="displayReceiptData" /></div>
          </div>
          <div class="receipt-print-actions">        <button v-if="!isReprint || mayReprint" class="btn btn-primary receipt-progress-button" :class="{working:printAnimating}" data-tour="receipt-print" :disabled="printing" @click="print()">
          <Icon name="download" /><span>{{ t(printing ? 'Sending receipt…' : 'Print receipt') }}</span>
        </button>
        <button v-if="useSilent && (!isReprint || mayReprint)" class="btn btn-outline" :disabled="printing" @click="print(true)">{{ t('Browser print') }}</button>
        <button v-if="useSilent && printManager.state.connection!=='connected'" class="btn btn-outline" :disabled="printing" @click="connectManager">{{ t('Connect Esafe Print Manager') }}</button>
        <span v-if="isReprint && !mayReprint" class="muted small reprint-note">{{ t('Printing it again is kept to whoever may reprint a receipt.') }}</span>
</div>
          <p class="print-live-status" role="status">{{ printStatus }}</p>
        </section>
        <aside class="receipt-tools">
          <div class="receipt-tabs" role="tablist" :aria-label="t('Receipt actions')">
            <button v-for="tab in receiptTabs" :id="'receipt-tab-'+tab.key" :key="tab.key" type="button" role="tab" :aria-selected="receiptTab===tab.key" :aria-controls="'receipt-panel-'+tab.key" :tabindex="receiptTab===tab.key ? 0 : -1" :class="{on:receiptTab===tab.key, 'whatsapp-tab':tab.key==='whatsapp'}" @click="selectReceiptTab(tab.key)" @keydown="tabKey($event,tab.key)"><Icon :name="tab.icon" />{{ t(tab.label) }}</button>
          </div>
          <section v-for="tab in receiptTabs" :id="'receipt-panel-'+tab.key" :key="tab.key" v-show="receiptTab===tab.key" role="tabpanel" :aria-labelledby="'receipt-tab-'+tab.key" class="receipt-tab-panel">
            <template v-if="tab.key==='whatsapp'"><CustomerMessageComposer v-if="receiptTab==='whatsapp' && canShareReceipt" desktop :invoice="receipt.name" :customer="profileCustomer" :mobile-number="receipt.customer_phone" :image-source="() => receiptView?.$el"/><p v-if="!canShareReceipt" class="muted">{{ t('Sync this receipt before sharing an e-invoice.') }}</p></template>
            <template v-if="tab.key==='share'"><CustomerMessageComposer v-if="receiptTab==='share' && canShareReceipt" :invoice="receipt.name" :customer="profileCustomer" :mobile-number="receipt.customer_phone" :image-source="() => receiptView?.$el"/><p v-if="!canShareReceipt" class="muted">{{ t('Sync this receipt before sharing an e-invoice.') }}</p></template>
            <template v-if="tab.key==='customer'">        <form v-if="customerEditorOpen" class="share-card" @submit.prevent="saveCustomerDetails">
          <label class="share-mobile">
            <span>{{ t('Contact number') }}</span>
            <input :ref="setPhoneInput" v-model.trim="customerPhone" type="tel" inputmode="tel"
              autocomplete="tel" maxlength="32" required :disabled="customerSaving" />
          </label>
          <label v-if="customerNameOpen" class="share-mobile">
            <span>{{ t('Customer name (optional)') }}</span>
            <input :ref="setNameInput" v-model.trim="customerName" autocomplete="name"
              maxlength="140" :disabled="customerSaving" />
          </label>
          <div class="share-help muted small">{{ t('Leave the name blank to use the contact number on this invoice.') }}</div>
          <div class="share-actions">
            <button v-if="!customerNameOpen" type="button" class="btn btn-outline"
              :disabled="customerSaving" @click="showCustomerName">{{ t('Add name') }}</button>
            <button type="button" class="btn btn-outline" :disabled="customerSaving" @click="customerEditorOpen = false">{{ t('Cancel') }}</button>
            <button class="btn btn-primary" :disabled="customerSaving">{{ t('Save details') }}</button>
          </div>
        </form>
<div class="receipt-customer-actions">        <button v-if="(receipt.can_edit_customer_details ?? receipt.can_edit_walk_in) && !session.offline && !receipt.offline"
          class="btn btn-outline" :aria-expanded="customerEditorOpen" @click="openCustomerDetails">
          {{ t('Change customer name') }}
        </button>
        <button v-if="receipt.can_link_customer && !session.offline && !receipt.offline"
          class="btn btn-outline" @click="linkCustomerOpen = true">
          {{ t('Add customer to invoice') }}
        </button>
        <button v-if="profileCustomer && session.permissions.customers && !receipt.offline" type="button" class="btn btn-outline" @click="openCustomerProfile">{{ t('Customer profile') }}</button>
</div></template>
            <div v-if="tab.key==='tools'" class="receipt-other-actions">        <button v-if="!receipt.offline && !receipt.is_return && session.permissions.warranties" class="btn btn-outline" @click="router.push({path:'/warranties',query:{invoice:receipt.name}}); emit('close')"><Icon name="shield" />{{ t('Warranty service') }}</button>
        <button
          v-if="!receipt.is_return && !receipt.offline && canRefund && !otherCompany"
          class="btn btn-outline refund-btn"
          data-tour="receipt-refund"
          @click="$emit('refund', receipt.name)"
        >
          {{ t('Refund…') }}
        </button>
        <!-- Swap goods in one step: the same picker as a refund, then the sell
             screen for what the customer takes instead. -->
        <button
          v-if="!receipt.is_return && !receipt.offline && canExchange && !soldInOtherCurrency && !otherCompany"
          class="btn btn-outline"
          data-tour="receipt-exchange"
          @click="$emit('exchange', receipt.name)"
        >
          <Icon name="exchange" /> {{ t('Exchange…') }}
        </button>
        <!-- Refunds live in History (one money-flow path), jump there with
             this sale already open rather than duplicating the flow here. -->
        <button
          v-if="showOpenInHistory && !receipt.offline"
          class="btn btn-outline"
          @click="$emit('open-in-history', receipt.name)"
        >
          {{ t('Open in History') }}
        </button>
        <button
          v-if="session.settings.enable_email_receipt && !receipt.offline"
          class="btn btn-outline"
          :disabled="emailing"
          @click="emailReceipt"
        >
          {{ t('Email receipt') }}
        </button>
        <CashDrawerButton />
        <button v-if="allowPermanentDelete && isReprint && session.permissions.is_manager && session.permissions.can_delete_sales !== false && !receipt.offline"
          class="btn btn-outline" :disabled="session.offline || printing" @click="deleteSaleOpen = true">
          {{ t('Delete sale…') }}
        </button>
</div>
          </section>
        </aside>
      </div>
      <footer class="modal-footer receipt-finish"><button ref="finishButton" class="btn btn-primary" data-sales-finish aria-keyshortcuts="F10" :data-pos-sound="canThankCustomer ? 'off' : undefined" @click="finishReceipt">
          {{ canThankCustomer ? Number(receipt.change_amount) > 0 ? t('Change handed over') : t('Thank customer') : receipt.is_return ? t('Done') : t('New Sale') }}
          <kbd class="key-hint" aria-hidden="true">F10</kbd>
        </button></footer>

    </div>
  </div>
  <Teleport to="body">      <div v-if="!deleteSaleOpen && !greetingOpen" class="receipt-print-source" aria-hidden="true" :style="{width:receiptPaperWidth+'mm'}"><ReceiptView ref="receiptView" :receipt="displayReceiptData" printable /></div></Teleport>
  <SaleThankYou v-if="greetingOpen" :receipt="receipt" @close="$emit('close')" />
  <CustomerModal v-if="linkCustomerOpen" :invoice-receipt="receipt"
    @close="linkCustomerOpen = false" @linked="onCustomerLinked" />
  <DeleteSaleDialog v-if="deleteSaleOpen" :invoice="receipt.name" :doctype="receipt.doctype"
    @close="deleteSaleOpen = false" @deleted="onSaleDeleted" />
</template>

<script setup>
import Icon from './Icon.vue'
import CustomerMessageComposer from './CustomerMessageComposer.vue'
import { useRouter } from 'vue-router'
import ReceiptView from './ReceiptView.vue'
import CashDrawerButton from './printing/CashDrawerButton.vue'
import CustomerModal from './CustomerModal.vue'
import DeleteSaleDialog from './DeleteSaleDialog.vue'
import SaleThankYou from './SaleThankYou.vue'
import { playSaleGreeting } from '../posSounds'
import { displayReceipt } from '../customerDisplay'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { call, OfflineError } from '../api'
import { useSessionStore } from '../stores/session'
import { money } from '../format'
import { t } from '../i18n'
import { printReceipt } from '../receiptPrint'
import { receiptLayoutFor } from '../receiptLayout.js'
import { nativeReceipt, printManager, printStatusMessage, silentPrinting, cashDrawer } from '../printing/index.js'
import { automaticReceiptEnabled } from '../printing/autoReceipt.js'

const props = defineProps({
  showOpenInHistory: { type: Boolean, default: false },
  receipt: Object,
  canRefund: { type: Boolean, default: false },
  canExchange: { type: Boolean, default: false },
  // Opened later, from History or Customers: printing it again is a reprint.
  reprint: { type: Boolean, default: false },
  autoPrint: { type: Boolean, default: false },
  allowPermanentDelete: { type: Boolean, default: false },
  checkoutCompletion: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'refund', 'exchange', 'open-in-history', 'updated', 'deleted'])

const session = useSessionStore()
const canShareReceipt = computed(() => !props.receipt.offline && !session.offline && navigator.onLine !== false)
const receiptTab = ref(canShareReceipt.value ? 'whatsapp' : 'tools')
const receiptTabs = [
  {key:'whatsapp',label:'WhatsApp',icon:'whatsapp'},
  {key:'share',label:'Send e-invoice',icon:'globe'},
  {key:'customer',label:'Customer',icon:'person'},
  {key:'tools',label:'More',icon:'settings'},
]
function selectReceiptTab(key) { receiptTab.value = key }
function tabKey(event, key) {
  const index = receiptTabs.findIndex(tab => tab.key === key)
  const next = event.key === 'ArrowRight' ? (index+1)%4 : event.key === 'ArrowLeft' ? (index+3)%4 : event.key === 'Home' ? 0 : event.key === 'End' ? 3 : -1
  if (next < 0) return
  event.preventDefault(); receiptTab.value = receiptTabs[next].key
  document.getElementById('receipt-tab-'+receiptTab.value)?.focus()
}
const shareUrl = ref(props.receipt.e_invoice_url || '')
const displayReceiptData = computed(() => ({...props.receipt,e_invoice_url:shareUrl.value || props.receipt.e_invoice_url || ''}))
let shareGeneration = 0
watch(() => [props.receipt.name, props.receipt.e_invoice_url, props.receipt.offline], async () => {
  const generation = ++shareGeneration
  shareUrl.value = props.receipt.e_invoice_url || ''
  if (shareUrl.value || !canShareReceipt.value) return
  try {
    const details = await call('esafepos.api.sales.receipt_share_link', {invoice:props.receipt.name}, {timeout:2500})
    if (generation === shareGeneration) shareUrl.value = details.url || ''
  } catch { /* Keep the receipt available when link preparation is offline. */ }
}, {immediate:true})
const receiptPaperWidth = computed(() => Number.parseFloat(props.receipt.receipt_settings?.receipt_paper_width) || 80)
const previewCanvas = ref(null), previewPaper = ref(null), previewScale = ref(1)
let previewObserver
function fitPreview() {
  const canvas = previewCanvas.value, paper = previewPaper.value
  if (!canvas || !paper) return
  previewScale.value = Math.min(1, (canvas.clientWidth-24)/paper.offsetWidth, (canvas.clientHeight-16)/paper.scrollHeight)
}
onMounted(async () => {
  await nextTick()
  previewObserver = new ResizeObserver(fitPreview)
  if (previewCanvas.value) previewObserver.observe(previewCanvas.value)
  if (previewPaper.value) previewObserver.observe(previewPaper.value)
  fitPreview()
})
onBeforeUnmount(() => { shareGeneration++; previewObserver?.disconnect() })
const receiptJob = computed(() => printManager.state.jobs.filter(job => job.role === 'receipt' && job.reference?.name === props.receipt.name).sort((a,b)=>(b.updatedAt||0)-(a.updatedAt||0))[0])
const printAnimating = computed(() => printing.value || ['prepared','queued','preparing','submitting'].includes(receiptJob.value?.state))
const printStatus = computed(() => printing.value ? t('Preparing and sending receipt…') : receiptJob.value ? t(printStatusMessage(receiptJob.value)) : t('Print or share this receipt.'))
const router = useRouter()
const receiptView = ref(null)
const finishButton = ref(null)
const greetingOpen = ref(false)
const canThankCustomer = computed(() => props.checkoutCompletion && !props.reprint && !props.receipt.is_return)
function dismissReceipt() {
  if (canThankCustomer.value) {
    finishButton.value?.focus()
    return
  }
  outputActive = false
  emit('close')
}
function finishReceipt() {
  // Printing belongs to the completed sale. Never hold the next sale behind
  // printer discovery, server authorization, reporting or a failed connection.
  outputActive = false
  if (!canThankCustomer.value) { emit('close'); return }
  if (greetingOpen.value) return
  greetingOpen.value = true
  if (displayReceipt.value?.receipt === props.receipt.name) {
    displayReceipt.value = { ...displayReceipt.value, greeting: true }
  }
  playSaleGreeting()
}
const profileCustomer = computed(() => props.receipt.linked_customer ||
  (!props.receipt.walk_in_code && props.receipt.customer !== session.defaultCustomer ? props.receipt.customer : null))
const linkCustomerOpen = ref(false)
const deleteSaleOpen = ref(false)
function onSaleDeleted(result) {
  deleteSaleOpen.value = false
  emit('deleted', result)
  emit('close')
}
const printing = ref(false)
const emailing = ref(false)
const shareOpen = ref(false)
const whatsappShare = ref(false)
const customerEditorOpen = ref(false)
const customerSaving = ref(false)
const customerPhone = ref('')
const customerPhoneInput = ref(null)
const customerName = ref('')
const customerNameOpen = ref(false)
const customerNameInput = ref(null)
const setPhoneInput = element => { customerPhoneInput.value = element }
const setNameInput = element => { customerNameInput.value = element }

function onCustomerLinked(updated) {
  linkCustomerOpen.value = false
  customerEditorOpen.value = false
  shareOpen.value = false
  emit('updated', updated)
  session.notify(t('Customer linked to invoice'))
}

async function openCustomerDetails() {
  if (!customerEditorOpen.value) {
    customerPhone.value = props.receipt.customer_phone || ''
    customerName.value = props.receipt.receipt_name || ''
    customerNameOpen.value = Boolean(customerName.value)
  }
  shareOpen.value = false
  customerEditorOpen.value = true
  await nextTick()
  customerPhoneInput.value?.focus()
}

async function showCustomerName() {
  customerNameOpen.value = true
  await nextTick()
  customerNameInput.value?.focus()
}

async function saveCustomerDetails() {
  if (customerSaving.value) return
  customerSaving.value = true
  try {
    const updated = await call('esafepos.api.sales.save_walk_in_details', {
      invoice: props.receipt.name,
      mobile_no: customerPhone.value,
      ...(customerNameOpen.value ? { customer_name: customerName.value } : {}),
    })
    emit('updated', updated)
    customerEditorOpen.value = false
    session.notify(t('Customer details saved'))
  } catch (error) {
    session.notify(error.message, true)
  } finally {
    customerSaving.value = false
  }
}

// A sale of another company (a manager covering outlets of two companies).
const otherCompany = computed(
  () => Boolean(props.receipt?.company && session.company) && props.receipt.company !== session.company
)

// Exchanges stay in the outlet's currency (esafepos.currency): a sale in
// another currency is refunded and the new goods rung up as a new sale.
const soldInOtherCurrency = computed(
  () =>
    Boolean(props.receipt?.company_currency) &&
    Boolean(props.receipt?.currency) &&
    props.receipt.currency !== props.receipt.company_currency
)

function toggleShare() { whatsappShare.value = false; shareOpen.value = !shareOpen.value }
function openWhatsAppShare() { whatsappShare.value = true; customerEditorOpen.value = false; shareOpen.value = true }
function openCustomerProfile() {
  if (!profileCustomer.value) return
  router.push({path: '/customers', query: {customer: profileCustomer.value}})
  emit('close')
}

async function emailReceipt() {
  emailing.value = true
  try {
    // Try the address on file first; if there is none (or it fails), ask once.
    const res = await call('esafepos.api.sales.email_receipt', { invoice: props.receipt.name })
    session.notify(t('Receipt emailed to {email}', { email: res.email }))
  } catch (e) {
    const typed = (window.prompt(t('Email the receipt to:'), '') || '').trim()
    if (!typed) {
      if (e.message) session.notify(e.message, true)
      return
    }
    try {
      const res = await call('esafepos.api.sales.email_receipt', {
        invoice: props.receipt.name,
        email: typed,
      })
      session.notify(t('Receipt emailed to {email}', { email: res.email }))
    } catch (e2) {
      session.notify(e2.message, true)
    }
  } finally {
    emailing.value = false
  }
}

// A copy printed again (Who can do what, Reprint a receipt): opened later
// from History or Customers, or printed a second time from this screen. The
// sale's own first print never is (0.60.0: until then only a network printer
// checked it, and a refused one fell back to the browser).
const printedOnce = ref(false)
const isReprint = computed(() => props.reprint || printedOnce.value)
const mayReprint = computed(() => session.permissions?.can_reprint !== false)
const nativeConfig = computed(() => props.receipt.printing_defaults || session.settings.esafe_printing || {})
const offlinePrinting = () => session.offline || props.receipt.offline || navigator.onLine === false
const useSilent = computed(() => !!nativeConfig.value.silent)

async function connectManager() {
  printing.value = true
  try { await printManager.resume(); await printManager.connect({ explicit: true }) }
  catch (error) { session.notify(error.message, true) }
  finally { printing.value = false }
}
onMounted(async () => {
  if (canThankCustomer.value) finishButton.value?.focus()
  if (props.autoPrint && !props.reprint) {
    if (outputActive && !greetingOpen.value && !deleteSaleOpen.value && !printedOnce.value && automaticReceiptEnabled(props.receipt.pos_profile || session.posProfile, nativeConfig.value) && (useSilent.value || offlinePrinting())) {
      await nextTick()
      await print(false, true)
    } else {
      try { await openAfterPayment() }
      catch { session.notify(t('Cash drawer opening was not confirmed. Check the drawer before opening it manually.'), true) }
    }
  }
})
let outputActive = true
onBeforeUnmount(() => { outputActive = false })
const canOutput = () => outputActive && !greetingOpen.value && !deleteSaleOpen.value
let paymentDrawer
function openAfterPayment() {
  if (!paymentDrawer) paymentDrawer = cashDrawer.beforeReceipt({ receipt: props.receipt, profile: props.receipt.pos_profile || session.posProfile,
    user: session.user, offline: offlinePrinting(), reprint: props.reprint })
  return paymentDrawer
}
async function print(forceBrowser = false, automatic = false) {
  if (!outputActive || printing.value) return
  const again = isReprint.value
  if (again && !mayReprint.value) {
    session.notify(t('You are not allowed to reprint a receipt'), true)
    return
  }
  // Start the pulse now; native receipt rendering can run while it is submitted.
  const drawerReady = props.autoPrint && !again ? openAfterPayment() : Promise.resolve()
  drawerReady.catch(() => {}) // The native path awaits it after rendering.
  if (props.autoPrint && !again && (forceBrowser || !useSilent.value)) {
    printing.value = true
    try { await drawerReady }
    catch (error) {
      session.notify(error.message, true)
      if (automatic || !window.confirm(t('Drawer opening was not confirmed. Print the receipt without retrying the drawer?'))) return
    } finally { printing.value = false }
    if (!outputActive || greetingOpen.value || deleteSaleOpen.value) return
  }
  if (!forceBrowser && useSilent.value) {
    printing.value = true
    try {
      await nextTick()
      if (!canOutput()) return
      const result = await nativeReceipt(props.receipt, document.getElementById('receipt-print'), {
        reprint: again, automatic,
        // Once automatic rendering starts it owns a snapshot. Finishing the
        // sale must not cancel its output while the cashier starts another sale.
        shouldPrint: automatic ? () => true : canOutput,
        beforeDispatch: async () => {
          try { await drawerReady }
          catch (error) {
            if (automatic || !window.confirm(t('Drawer opening was not confirmed. Print the receipt without retrying the drawer?'))) {
              // A drawer authorization/network failure must pause automatic
              // output, not accidentally trigger the browser fallback below.
              throw new Error(error.message)
            }
          }
        },
      })
      if (result) {
        printedOnce.value = !!result.agentJobId || result.state === 'unknown'
        session.notify(t(printStatusMessage(result)), ['failed', 'unknown'].includes(result.state))
        return
      }
      // Connectivity can change while preparing the job. A null result means
      // nothing was dispatched, so the local browser receipt is safe to use.
    } catch (error) {
      if (!(error instanceof OfflineError)) { session.notify(error.message, true); return }
      // API network failures happen before native submission. Fall back only
      // while this receipt is open; uncertain native acceptance is a job state.
      session.markOffline()
    }
    finally { printing.value = false }
  }
  if (!canOutput()) return
  if (forceBrowser && printManager.state.jobs.some((job) => job.reference?.name === props.receipt.name && job.state === 'unknown') &&
      !window.confirm(t('An Esafe print may already have reached the printer. Continue with an additional browser copy?'))) return
  // Asked of the server before anything prints, and kept in the audit log.
  // Offline it cannot be asked: the permission the till holds decides.
  if (again && !offlinePrinting()) {
    try {
      await call('esafepos.api.printing.allow_reprint', { invoice: props.receipt.name })
    } catch (e) {
      if (!(e instanceof OfflineError)) { session.notify(e.message, true); return }
      session.markOffline()
    }
  }
  if (!canOutput()) return
  // Priority: ESC/POS network printer -> the POS Profile's Print Format
  // (ERPNext print view) -> the built-in receipt via the browser dialog.
  if (!forceBrowser && session.printerConfigured && !offlinePrinting()) {
    printing.value = true
    try {
      await call('esafepos.api.printing.print_receipt', {
        invoice: props.receipt.name,
        // The reprint was allowed (and logged) above: the printer is not asked again.
        reprint: 0,
      })
      session.notify(t('Receipt sent to printer'))
      printedOnce.value = true
      return
    } catch (e) {
      session.notify(t('Printer failed ({error}), using browser print', { error: e.message }), true)
    } finally {
      printing.value = false
    }
  }
  if (!canOutput()) return
  if (!forceBrowser && session.printFormat && !offlinePrinting()) {
    // Use the sale's ACTUAL doctype (POS Invoice or Sales Invoice, per the
    // profile's mode), hardcoding "POS Invoice" broke custom Print Formats in
    // Sales-Invoice mode.
    const doctype = props.receipt.doctype || session.invoiceMode || 'POS Invoice'
    const url =
      `/printview?doctype=${encodeURIComponent(doctype)}` +
      `&name=${encodeURIComponent(props.receipt.name)}` +
      `&format=${encodeURIComponent(session.printFormat)}` +
      `&no_letterhead=0&trigger_print=1`
    window.open(url, '_blank')
    printedOnce.value = true
    return
  }
  printing.value = true
  try {
    await nextTick()
    const source = document.getElementById('receipt-print')
    const binding = await printManager.binding(props.receipt.pos_profile || session.posProfile).catch(() => ({}))
    if (!canOutput()) return
    const opened = await printReceipt(source, receiptLayoutFor(source, binding), { shouldPrint: canOutput })
    if (opened !== false) printedOnce.value = true
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    printing.value = false
  }
}
</script>

<style scoped>
.handover-note { margin-bottom: 14px; padding: 14px; background: var(--surface-2); border-radius: var(--radius); line-height: 1.5; font-size: 13px; }
.handover-note p { margin: 0; }
.handover-note p + p { margin-top: 8px; }
.reprint-note { align-self: center; max-width: 220px; }
.offline-banner {
  background: rgba(245, 166, 35, 0.14);
  color: #9a6a0a;
  border-radius: var(--radius);
  padding: 12px 16px;
  text-align: center;
  margin-bottom: 16px;
  font-weight: 600;
}
.giftcard-banner {
  background: rgba(19, 167, 149, 0.08);
  color: var(--brand-dark);
  border-radius: var(--radius);
  padding: 12px 16px;
  text-align: center;
  margin-bottom: 16px;
  font-weight: 600;
}
.change-banner {
  background: rgba(19, 167, 149, 0.1);
  color: var(--brand-dark);
  border-radius: var(--radius);
  padding: 12px 16px;
  font-size: 16px;
  text-align: center;
  margin-bottom: 16px;
}
.refund-btn { margin-inline-end: auto; color: var(--red); }
.company-note {
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 10px 14px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 14px;
}
.share-card {
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  background: var(--surface-2);
  padding: 14px;
  margin-bottom: 14px;
}
.modal-footer { flex-wrap: wrap; }
.receipt-progress { flex: 0 0 100%; display: flex; align-items: center; gap: 6px; margin: 0; }
.receipt-progress .icon { animation: receipt-sending 1.4s linear infinite; }
@keyframes receipt-sending { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .receipt-progress .icon { animation: none; } }
.share-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.share-mobile { display: grid; gap: 6px; font-size: 12px; font-weight: 700; }
.share-mobile input { width: 100%; background: var(--card-bg); }
.share-actions { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 10px; }
.share-actions .btn { padding: 9px 8px; font-size: 12px; }
.share-link { display: grid; gap: 6px; margin-top: 10px; font-size: 12px; font-weight: 700; }
.share-link small { color: var(--text-muted); font-weight: 500; }
.share-link input { width: 100%; min-height: 44px; padding: 9px 10px; color: var(--text); background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; font-size: 13px; user-select: all; }
.share-note { margin-top: 9px; line-height: 1.4; }
@media (max-width: 460px) {
  .share-actions { grid-template-columns: 1fr; }
}
</style><style scoped>
/* Wide, fitted receipt preview with a separate action workspace. */
.receipt-workspace { width:min(1140px,calc(100vw - 32px)); height:min(840px,calc(100dvh - 32px)); max-height:calc(100dvh - 32px); overflow:hidden; }
.receipt-workspace .modal-header { flex:none; padding:16px 20px; }
.receipt-workspace .modal-header small { display:block; font-weight:400; color:var(--text-muted); font-size:11px; margin-top:4px; }
.receipt-workspace-body { display:grid; grid-template-columns:minmax(0,1fr) minmax(340px,.85fr); gap:22px; padding:16px 20px; flex:1; min-height:0; overflow:hidden; }
.receipt-pane { min-width:0; min-height:0; display:flex; flex-direction:column; align-items:stretch; }
.receipt-notices:empty { display:none; }
.receipt-notices :is(.handover-note,.offline-banner,.company-note,.change-banner,.giftcard-banner) { padding:8px 10px; font-size:12px; margin-bottom:8px; }
.receipt-printer { position:relative; flex:none; padding:14px 16px 8px; text-align:center; font-size:11px; color:var(--text-muted); background:linear-gradient(140deg,var(--surface-2),var(--card-bg)); border:1px solid var(--border); border-radius:14px 14px 0 0; }
.printer-slot { position:absolute; inset:6px 12% auto; height:4px; border-radius:4px; background:#16181b; box-shadow:0 1px 0 #fff3; }
.printer-light { display:inline-block; width:5px; height:5px; margin-inline-end:5px; background:var(--text-muted); border-radius:50%; }
.printer-active .printer-light { background:var(--brand-dark); animation:printer-blink .8s ease-in-out infinite alternate; }
.receipt-canvas { position:relative; flex:1; min-height:100px; overflow:hidden; background:color-mix(in srgb,var(--surface-2) 75%,var(--border)); border:1px solid var(--border); border-top:0; border-radius:0 0 12px 12px; }
.receipt-paper,.receipt-print-source { --text:#202830; --text-muted:#536170; --border:#d4dbe2; --border-subtle:#e7edf2; --card-bg:#fff; --surface-2:#f4f6f8; --input-bg:#fff; --brand-dark:#1d5938; }
.receipt-paper { position:absolute; left:50%; top:8px; width:360px; max-width:none; background:white; color:#202830; transform-origin:top center; box-shadow:0 8px 25px #0002; }
.receipt-paper :deep(.receipt) { color:#202830; background:#fff; border:0; border-radius:0; }
.receipt-paper :deep(.muted) { color:#536170; }
.paper-feeding .receipt-paper :deep(.receipt) { animation:receipt-feed 1.3s ease-in-out infinite; }
.receipt-print-actions { display:flex; gap:7px; justify-content:center; flex-wrap:wrap; padding-top:10px; }
.receipt-print-actions .btn { min-height:38px; font-size:12px; }
.print-live-status { flex:none; text-align:center; color:var(--text-muted); font-size:11px; margin:7px 0 0; }
.receipt-tools { min-width:0; min-height:0; display:flex; flex-direction:column; }
.receipt-tabs { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:4px; padding:4px; background:var(--surface-2); border:1px solid var(--border); border-radius:12px; flex:none; }
.receipt-tabs button { padding:9px 4px; font-size:11px; display:flex; align-items:center; justify-content:center; gap:5px; border-radius:8px; color:var(--text-muted); }
.receipt-tabs button.on { background:var(--card-bg); color:var(--text); box-shadow:var(--shadow-control); }
.receipt-tabs button.whatsapp-tab.on { color:#146b38; background:#e6f6eb; }
.receipt-tab-panel { margin-top:12px; min-height:0; overflow:auto; flex:1; }
.receipt-other-actions,.receipt-customer-actions { display:grid; grid-template-columns:1fr 1fr; gap:8px; align-content:start; }
.receipt-other-actions .btn,.receipt-customer-actions .btn { font-size:12px; min-height:42px; white-space:normal; }
.receipt-finish { flex:none; justify-content:flex-end; }
.receipt-print-source { position:fixed; left:-12000px; top:0; pointer-events:none; color:#202830; background:#fff; }
.receipt-progress-button { position:relative; overflow:hidden; isolation:isolate; }
.receipt-progress-button.working::after { content:''; position:absolute; inset:0; width:35%; background:#ffffff22; animation:receipt-button-progress 1s ease-in-out infinite; z-index:-1; }
@keyframes receipt-button-progress { from { transform:translateX(-100%); } to { transform:translateX(300%); } }
@media(prefers-reduced-motion:reduce) { .receipt-progress-button.working::after { animation:none; } }
@keyframes receipt-feed { 0%,100% { transform:translateY(-3px); } 50% { transform:translateY(5px); } }
@keyframes printer-blink { to { opacity:.35; } }
@media(max-width:760px) { .receipt-workspace { width:calc(100vw - 16px); height:calc(100dvh - 16px); max-height:calc(100dvh - 16px); }.receipt-workspace-body { grid-template-columns:minmax(0,1fr); grid-template-rows:minmax(160px,1fr) minmax(160px,1fr); gap:12px; padding:10px; }.receipt-workspace .modal-header { padding:10px 14px; }.receipt-notices .handover-note { font-size:10px; padding:4px; }.receipt-tabs button { font-size:10px; }.receipt-print-actions { padding-top:6px; }.receipt-print-actions .btn { min-height:30px; padding:5px 8px; }.print-live-status { display:none; }.receipt-finish { padding:10px; } }
@media(prefers-reduced-motion:reduce) { .printer-active .printer-light,.paper-feeding .receipt-paper :deep(.receipt) { animation:none; } }

</style>
