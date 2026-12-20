<!-- Copyright (c) 2026 Esafe (PVT) LTD
     SPDX-License-Identifier: AGPL-3.0-only
     "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md. -->
<template>
  <div class="sell" @click.capture="playOrderingClick">
    <Teleport to="#sell-header-tools" defer>
      <button type="button" class="btn btn-icon sell-header-tool" :title="t('Sales keyboard shortcuts (F9)')" :aria-label="t('Sales keyboard shortcuts')" @click="shortcutsOpen = true"><Icon name="help" :size="18" /><kbd class="key-hint" aria-hidden="true">F9</kbd></button>
      <button type="button" class="btn btn-icon sell-header-tool" data-pos-sound="off"
        :title="t('POS sounds')" :aria-label="t('POS sounds')" @click="soundSettingsOpen = true">
        <Icon name="volume" :size="18" />
      </button>
      <button v-if="session.settings.enable_price_checker" type="button"
        class="btn btn-icon sell-header-tool" :title="t('Look up a price without selling')"
        :aria-label="t('Price check')" @click="priceCheckOpen = true">
        <Icon name="tag" :size="18" /><kbd class="key-hint" aria-hidden="true">F8</kbd>
      </button>
      <CustomerDisplayQuickBar v-if="session.settings.enable_customer_display" @settings="displayControlsOpen = true" />
      <label v-if="!showBundles && !showFavourites" class="sell-header-tool catalog-view" :title="t('Item view')">
        <Icon :name="itemMode === 'image' ? 'grid' : itemMode" :size="18" />
        <select class="catalog-mode" :aria-label="t('Item view')" v-model="itemMode">
          <option value="list">{{ t('List') }}</option>
          <option value="image">{{ t('Images') }}</option>
          <option value="detail">{{ t('Images and full descriptions') }}</option>
        </select>
      </label>
    </Teleport>
    <CustomerDisplayControls v-if="displayControlsOpen" @close="displayControlsOpen = false" />
    <SalesShortcuts v-if="shortcutsOpen" @close="shortcutsOpen = false" />
    <PosSoundSettings v-if="soundSettingsOpen" @close="soundSettingsOpen = false" />
    <!-- "Per cashier" shift scope: the drawer belongs to whoever opened it. -->
    <div v-if="session.shiftComputerBlocked" class="shift-owner-banner">
      <Icon name="warning" /> {{ t('This shift is assigned to another computer. Ask a manager to move it from the Register page.') }}
    </div>
    <div v-if="session.sellBlockedBy" class="shift-owner-banner">
      <Icon name="warning" />
      {{ t('This shift belongs to {name}. Close it and open your own to sell.', { name: session.sellBlockedBy }) }}
    </div>
    <div class="sell-workspace">
    <section class="catalog">
      <div class="catalog-heading"><div><h1>{{ t('Make a sale') }}</h1><p>{{ session.myOutlet?.name || session.posProfile }}</p></div><span class="catalog-context">{{ t('Products') }}</span></div>
      <div v-if="storeFavorites.pendingCount || storeFavorites.error" class="favorites-status" role="status"><span>{{ storeFavorites.error || t('{count} favorite changes waiting to sync', { count: storeFavorites.pendingCount }) }}</span><button class="btn btn-ghost" :disabled="storeFavorites.busy || session.offline" @click="storeFavorites.sync()">{{ t('Sync favorites') }}</button></div>
      <div v-for="(message, code) in storeFavorites.data.failures" :key="'failed-' + code" class="favorite-conflict" role="alert"><p>{{ storeFavorites.data.items?.[code]?.item_name || code }}: {{ message }}</p><button class="btn btn-outline" @click="storeFavorites.discard(code)">{{ t('Discard favorite change') }}</button></div>
      <div v-for="[code] in storeFavorites.conflicts" :key="code" class="favorite-conflict" role="status"><p>{{ t('Store favorites changed on another till') }}: <strong>{{ storeFavorites.data.items?.[code]?.item_name || code }}</strong><br />{{ t('Store choice') }}: {{ t(storeFavorites.data.states[code]?.active ? 'Favorite' : 'Not a favorite') }}. {{ t('Your choice') }}: {{ t(storeFavorites.data.pending[code]?.active ? 'Favorite' : 'Not a favorite') }}.</p><button class="btn btn-outline" @click="storeFavorites.resolve(code, false)">{{ t('Keep store choice') }}</button><button class="btn btn-primary" @click="storeFavorites.resolve(code, true)">{{ t('Apply my choice') }}</button></div>
      <!-- An exchange is open: the goods coming back are already picked, this
           cart is what the customer takes instead. Nothing has posted yet. -->
      <div v-if="cart.exchange" class="exchange-banner">
        <span>
          <Icon name="exchange" />
          {{ t('Exchange against {invoice}, worth {amount}. Add what the customer is taking instead.', {
            invoice: cart.exchange.invoice,
            amount: money(cart.exchange.value),
          }) }}
        </span>
        <button class="btn btn-ghost btn-sm" @click="cart.cancelExchange()">{{ t('Cancel exchange') }}</button>
      </div>
      <div class="catalog-toolbar">
        <div class="search-box" data-tour="sell-search">
          <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="m21 21-4.3-4.3" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          <input
            ref="searchInput"
            :value="catalog.search"
            :placeholder="t('Search products or scan a barcode')"
            @input="onSearchInput($event.target.value)"
            @keydown="scanGuard.onKeydown"
            @keydown.enter="onSearchEnter"
          />
          <button v-if="catalog.search" class="btn-ghost clear" :aria-label="t('Clear search')" @click="catalog.clearSearch()"><Icon name="close" /></button>
          <kbd class="key-hint" aria-hidden="true">F2</kbd>
        </div>
        <div class="group-bar" data-tour="sell-groups">
          <button type="button" class="btn btn-outline store-favorites-filter" :class="{ active: showStoreFavorites }" :aria-pressed="showStoreFavorites" @click="showStoreFavorites = !showStoreFavorites; showFavourites = false; showBundles = false"><svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M12 21S2 15 2 8.5C2 2.5 9 1 12 6c3-5 10-3.5 10 2.5C22 15 12 21 12 21Z" fill="none" stroke="currentColor" stroke-width="1.8" /></svg>{{ t('Store favorites') }}</button>
          <button
            v-if="session.settings.enable_quick_keys"
            class="btn btn-outline btn-icon catalog-filter"
            :class="{ active: showFavourites }"
            :aria-pressed="showFavourites" :title="t('Favourites')" :aria-label="t('Favourites')"
            @click="toggleFavourites"
          >
            <Icon name="star" />
          </button>
          <button
            v-if="session.bundles.length"
            class="btn btn-outline btn-icon catalog-filter"
            :class="{ active: showBundles }"
            :aria-pressed="showBundles" :title="t('Bundles')" :aria-label="t('Bundles')"
            @click="showBundles = !showBundles; showFavourites = false; showStoreFavorites = false"
          >
            <Icon name="gift" />
          </button>
          <SearchSelect :label="t('Brand')" :model-value="catalog.brand" :options="brandOptions" @change="catalog.setBrand" />
          <SearchSelect :label="t('Item group')" :model-value="catalog.itemGroup" :options="groupOptions" @change="catalog.setGroup" />
        </div>
      </div>

      <div v-if="showBundles" class="bundle-grid">
        <div v-for="bundle in session.bundles" :key="bundle.name" class="bundle-card card">
          <div class="bundle-badge"><Icon name="gift" /> {{ t('BUNDLE') }}</div>
          <div class="bundle-title">{{ bundle.title }}</div>
          <ul class="bundle-list">
            <li v-for="component in bundle.items" :key="component.item_code">
              {{ component.qty }} × {{ component.item_name }}
            </li>
          </ul>
          <div class="bundle-foot">
            <span class="bundle-price">{{ money(bundle.bundle_price) }}</span>
            <button class="btn btn-primary" @click="addBundleToCart(bundle)">{{ t('Add') }}</button>
          </div>
          <button v-if="bundle.items.length === 1" class="btn btn-outline bundle-loose" @click="sellBundleLoose(bundle)">
            {{ t('Sell loose') }}
          </button>
        </div>
        <div v-if="!session.bundles.length" class="muted">{{ t('No bundles configured') }}</div>
      </div>
      <div v-else-if="showFavourites" class="fav-grid">
        <article
          v-for="fav in favourites"
          :key="fav.item_code"
          class="fav-card card"
        >
          <button class="btn btn-ghost fav-name" @click="inspectItem(fav)">{{ fav.quick_label || fav.item_name }}</button>
          <div class="fav-price">{{ money(fav.price) }}</div>
          <div v-if="fav.is_stock_item" class="muted small">{{ t('{qty} in stock', { qty: fav.actual_qty }) }}</div>
          <button class="btn btn-outline btn-sm" @click="addToCart(fav)">{{ t('Add') }}</button>
        </article>
        <ProcessingProgress v-if="favLoading" :label="t('')" />
        <div v-else-if="!favourites.length" class="muted">{{ t('No favourites configured. Add some in Settings → Features.') }}</div>
      </div>
      <ProductGrid v-else :favorites-only="showStoreFavorites" @speed-add="speedOpen = true" :mode="itemMode" data-tour="sell-products" @select="addToCart" @inspect="inspectItem" />
    </section>

    <CartPanel @pay="onPay" @park="parkOpen = true" @hold="openHold" @quotation="createQuotation" @invoice="createCustomerInvoice" @receipt="showReceipt">
      <template #header-actions>
        <button type="button" class="btn btn-outline btn-icon" data-tour="sell-parked"
          :title="t('Retrieve Sale')" :aria-label="t('Retrieve Sale')" @click="parkedOpen = true">
          <Icon name="folder-open" :size="18" /><kbd class="key-hint" aria-hidden="true">F7</kbd>
        </button>
        <button v-if="session.settings.enable_customer_display && !session.offline" type="button"
          class="btn btn-outline btn-icon" :title="t('Ask for contact number')" :aria-label="t('Ask for contact number')"
          :disabled="paymentOpen || cart.submitting" @click="askForContact">
          <Icon name="phone" :size="18" />
        </button>
      </template>
    </CartPanel>
    </div>

    <div v-if="speedOpen" class="modal-backdrop" @click.self="!speedBusy && (speedOpen = false)">
      <form class="modal card speed-add-modal" role="dialog" aria-modal="true" aria-label="Speed add item" @submit.prevent="saveSpeedItem">
        <h2>Speed add item</h2>
        <p>Code and barcode are generated. Leave the product name blank to generate one. A reminder tomorrow will ask you to finish the details. This item starts without stock tracking.</p>
        <label class="field"><span>Product name (optional)</span><input autofocus type="text" maxlength="140" v-model="speedName" placeholder="Enter product name" /></label>
        <label class="field"><span>Selling price</span><input type="number" min="0.01" step="0.01" required v-model.number="speedSell" /></label>
        <label class="field"><span>Buying price</span><input type="number" min="0" step="0.01" required v-model.number="speedBuy" /></label>
        <p v-if="speedError" role="alert">{{ speedError }}</p>
        <button type="button" class="btn btn-outline" :disabled="speedBusy" @click="speedOpen = false">Cancel</button>
        <button class="btn btn-primary" :disabled="speedBusy">{{ speedBusy ? 'Creating…' : 'Create and add to sale' }}</button>
      </form>
    </div>
    <PaymentOverlay v-if="paymentOpen" @close="paymentOpen = false" @done="onSaleDone" />
    <HoldModal v-if="holdOpen" @close="holdOpen = false" @done="onHeld" />
    <ParkedSalesModal v-if="parkedOpen" @close="parkedOpen = false" />
    <ReceiptModal v-if="receipt" :receipt="receipt" :auto-print="true" :checkout-completion="checkoutCompletion" @close="receipt = null" @updated="receipt = $event" />
    <SerialModal
      v-if="serialItem"
      :item="serialItem"
      @close="serialItem = null; serialEdits = null"
      @add="onSerialScanned"
    />
    <PasscodeModal
      v-if="passcodeOpen"
      @close="passcodeOpen = false"
      @approved="onDiscountApproved"
    />
    <PriceCheckModal v-if="priceCheckOpen" @close="priceCheckOpen = false" />
    <ItemDetailModal v-if="detailItem" :item="detailItem" :line="detailLine"
      @close="detailItem = null" @save="saveItemDetails" />

    <div v-if="parkOpen" class="modal-backdrop" @click.self="!parkBusy && (parkOpen = false)" @keydown.esc.stop.prevent="!parkBusy && (parkOpen = false)">
      <div class="modal" style="width: 420px">
        <div class="modal-header">{{ t('Park this sale') }}</div>
        <div class="modal-body">
          <input v-model="parkNote" :placeholder="t('Note (e.g. customer\'s name)')" style="width: 100%" />
        </div>
        <div class="modal-footer">
          <button class="btn btn-outline" :disabled="parkBusy" @click="parkOpen = false">{{ t('Cancel') }}</button>
          <button class="btn btn-primary" :disabled="parkBusy" @click="parkSale">{{ t('Park Sale') }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useFavoritesStore } from '../stores/favorites'
import ProcessingProgress from '../components/ProcessingProgress.vue'
import Icon from '../components/Icon.vue'
import SearchSelect from '../components/SearchSelect.vue'
import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import SalesShortcuts from '../components/SalesShortcuts.vue'
import { handleSalesShortcut } from '../salesShortcuts'
import { useRouter } from 'vue-router'
import { t } from '../i18n'
import { call, OfflineError } from '../api'
import { displayContactRequest, displayReceipt, requestDisplayContact, setDisplayMode } from '../customerDisplay'
import CustomerDisplayControls from '../components/CustomerDisplayControls.vue'
import CustomerDisplayQuickBar from '../components/CustomerDisplayQuickBar.vue'
import { money } from '../format'
import { useSessionStore } from '../stores/session'
import { scaleBarcodeOptions, useCatalogStore } from '../stores/catalog'
import { getCatalogItems, searchCatalog } from '../offline'
import { useCartStore } from '../stores/cart'
import ProductGrid from '../components/ProductGrid.vue'
import CartPanel from '../components/CartPanel.vue'
import PaymentOverlay from '../components/PaymentOverlay.vue'
import ParkedSalesModal from '../components/ParkedSalesModal.vue'
import HoldModal from '../components/HoldModal.vue'
import ReceiptModal from '../components/ReceiptModal.vue'
import PosSoundSettings from '../components/PosSoundSettings.vue'
import { playOrderSound, playOrderingClick } from '../posSounds'
import { nativeDocument, printStatusMessage, silentPrinting } from '../printing/index.js'
import SerialModal from '../components/SerialModal.vue'
import PasscodeModal from '../components/PasscodeModal.vue'
import PriceCheckModal from '../components/PriceCheckModal.vue'
import ItemDetailModal from '../components/ItemDetailModal.vue'
import { createScanGuard } from '../scanGuard'
import { parseScaleBarcode } from '../barcode'

const speedName = ref('')
const speedOpen = ref(false), speedBusy = ref(false), speedSell = ref(null), speedBuy = ref(0), speedError = ref('')
async function saveSpeedItem() {
  if (speedBusy.value) return
  speedBusy.value = true
  speedError.value = ''
  try {
    const item = await call('esafepos.api.items.speed_add_item', { pos_profile: session.posProfile, selling_price: speedSell.value, buying_price: speedBuy.value, item_name: speedName.value.trim() })
    cart.addItem(item)
    speedOpen.value = false
    speedSell.value = null
    speedName.value = ''
    session.notify('Item added. Product completion reminder created for tomorrow.')
  } catch (error) { speedError.value = error.message }
  finally { speedBusy.value = false }
}
const router = useRouter()
const session = useSessionStore()
const scanGuard = createScanGuard()
let scanTimer = null

// A barcode scanner fires characters as a fast burst. Add the item the instant
// it's scanned, without waiting for an Enter key (typed searches still need it).
function onSearchInput(value) {
  catalog.setSearch(value)
  clearTimeout(scanTimer)
  if (!value) {
    scanGuard.reset()
    return
  }
  if (value.length >= 3 && scanGuard.isScan(value)) {
    scanTimer = setTimeout(() => {
      if (catalog.search === value) onSearchEnter()
    }, 80)
  }
}
const catalog = useCatalogStore()
const cart = useCartStore()
const brandOptions = computed(() => [{ value:'', label:t('All brands') }, ...catalog.brands.map((brand) => ({ value:brand, label:brand }))])
const groupOptions = computed(() => [{ value:'', label:t('All item groups') }, ...session.itemGroups.map((group) => ({ value:group, label:group }))])

const paymentOpen = ref(false)
const shortcutsOpen = ref(false)
const parkedOpen = ref(false)
const parkOpen = ref(false)
const parkBusy = ref(false)
const parkNote = ref('')
const receipt = ref(null)
const checkoutCompletion = ref(false)
const soundSettingsOpen = ref(false)
const searchInput = ref(null)
const serialItem = ref(null)
const serialEdits = ref(null)
const priceCheckOpen = ref(false)
const displayControlsOpen = ref(false)
const detailItem = ref(null)
const detailLine = computed(() => cart.lines.find((line) => line.item_code === detailItem.value?.item_code && !line.bundle_key && !line.selling_uom))
const modeKey = 'esafepos-item-view'
const savedMode = localStorage.getItem(modeKey)
const itemMode = ref(['list', 'image', 'detail'].includes(savedMode) ? savedMode : 'image')
watch(itemMode, (mode) => localStorage.setItem(modeKey, mode))

const holdOpen = ref(false)
function openHold() {
  if (cart.lines.some((line) => line.selling_uom)) {
    session.notify(t('Use the stock unit for items placed on hold.'), true)
    return
  }
  holdOpen.value = true
}

// Goods put aside for a customer: the cart is cleared by the modal, the hold
// itself lives on the Holds screen from here on.
function onHeld() {
  holdOpen.value = false
  router.push('/holds')
}

onMounted(() => searchInput.value?.focus())
function salesKey(event) {
  handleSalesShortcut(event, { session, cart, document, actions: {
    F2: () => { searchInput.value?.focus(); searchInput.value?.select() },
    F3: () => document.querySelector('[data-tour="cart-customer"]')?.click(),
    F4: () => { const button = document.querySelector('[data-tour="cart-pay"]'); if (button && !button.disabled) button.click() },
    F6: () => { if (cart.lines.length) parkOpen.value = true },
    F7: () => { parkedOpen.value = true },
    F8: () => { if (session.settings.enable_price_checker) priceCheckOpen.value = true },
    F9: () => { shortcutsOpen.value = true },
  } })
}
onMounted(() => window.addEventListener('keydown', salesKey))
onBeforeUnmount(() => window.removeEventListener('keydown', salesKey))

// Ask the server what this basket costs while the cashier is still working it,
// so pressing Pay opens a screen that already knows the payable instead of
// waiting for a round trip (about 190 ms of pure latency on a cloud site).
watch(
  () => [
    cart.lines.length,
    cart.total,
    cart.customer?.name,
    cart.orderDiscountPercent,
    cart.appType,
  ],
  () => cart.prefetchQuote()
)

function hasStock(item, totalQty) {
  // Stock guard: no overselling stock items when negative stock is disallowed
  // (serialized items are covered by per-serial validation instead)
  if (!item.has_serial_no && item.is_stock_item && !session.allowNegativeStock && !session.offline) {
    if (Math.round(totalQty * 10000) / 10000 > (item.actual_qty || 0)) {
      session.notify(t('{item}: only {qty} in stock', { item: item.item_name, qty: item.actual_qty || 0 }), true)
      return false
    }
  }
  return true
}

function cartQty(item) {
  return cart.lines.filter((line) => line.item_code === item.item_code)
    .reduce((sum, line) => sum + line.qty * (line.conversion_factor || 1), 0)
}

function addToCart(item, serial = null, qty = 1) {
  const addQty = Number(qty) || 1
  if (!hasStock(item, cartQty(item) + addQty * (item.conversion_factor || 1))) return false
  if (item.has_serial_no && !serial) {
    // Strict: a serialized item can only enter the cart with a scanned serial
    if (session.offline) {
      session.notify(t('Serialized items cannot be sold offline'), true)
      return
    }
    serialItem.value = item
    return
  }
  if (serial && cart.hasSerial(serial)) {
    session.notify(t('Serial {serial} is already in this sale', { serial }), true)
    return
  }
  const added = cart.addItem(item, serial, addQty)
  if (added) playOrderSound()
  return added
}

function onSerialScanned(serial) {
  const item = serialItem.value
  serialItem.value = null
  if (addToCart(item, serial) && serialEdits.value) applyItemEdits(item, serialEdits.value)
  serialEdits.value = null
}

function inspectItem(item) {
  detailItem.value = item
}

function applyItemEdits(item, edits) {
  const index = cart.lines.findIndex((line) => line.item_code === item.item_code && !line.bundle_key &&
    (line.selling_uom || null) === (item.selling_uom || null))
  if (edits.price !== null) cart.setLinePrice(index, edits.price)
  if (edits.discount !== null) cart.setLineDiscount(index, edits.discount, edits.method)
}

function saveItemDetails(edits) {
  const unit = edits.unit
  const item = unit ? {
    ...detailItem.value, selling_uom: unit.uom, conversion_factor: unit.factor,
    whole_qty: unit.whole_qty, price: unit.price, standard_price: unit.price,
  } : { ...detailItem.value, price: edits.basePrice ?? detailItem.value.price,
    standard_price: edits.standardPrice ?? detailItem.value.standard_price ?? detailItem.value.price }
  const existing = unit ? cart.lines.find((line) => line.item_code === item.item_code && line.selling_uom === unit.uom) : detailLine.value
  if (!existing) {
    if (!addToCart(item, null, edits.qty)) {
      if (serialItem.value) {
        serialEdits.value = edits
        detailItem.value = null
      }
      return
    }
  } else if (!item.has_serial_no) {
    if (!hasStock(item, cartQty(item) + (edits.qty - existing.qty) * (existing.conversion_factor || 1))) return
    cart.setQty(cart.lines.indexOf(existing), edits.qty)
  }
  applyItemEdits(item, edits)
  detailItem.value = null
}

const storeFavorites = useFavoritesStore(), showStoreFavorites = ref(false)
let favoritesTimer
watch(() => [session.user, session.posProfile, session.myOutlet?.outlet], () => { storeFavorites.open().catch(error => session.notify(error.message, true)) }, { immediate: true })
watch(() => session.offline, offline => { if (!offline) storeFavorites.sync() })
onMounted(() => { favoritesTimer = setInterval(() => storeFavorites.open().catch(() => {}), 15000) })
onBeforeUnmount(() => clearInterval(favoritesTimer))
const showBundles = ref(false)
const showFavourites = ref(false)
const favourites = ref([])
const favLoading = ref(false)
watch(() => [...new Set([...favourites.value.map(item => item.item_code), ...Object.keys(storeFavorites.data.items || {})])], codes => { catalog.liveExtraCodes = codes }, { immediate: true })
onBeforeUnmount(() => { catalog.liveExtraCodes = [] })

// The favourites are read once, so their counts follow every sale and return
// the way the grid's tiles do: until 0.56.1 a favourite kept the count it was
// read with, and an item sold out and brought back stayed at 0 there.
// (An action subscription made in setup ends with this screen.)
catalog.$onAction(({ name, args }) => {
  storeFavorites.applyCatalog(name, args[0])
  if (!favourites.value.length) return
  if (name === 'applyStock') {
    const levels = args[0] || {}
    for (const fav of favourites.value) {
      if (fav.item_code in levels) fav.actual_qty = levels[fav.item_code]
    }
  } else if (name === 'applyStockDelta') {
    for (const line of args[0] || []) {
      const fav = favourites.value.find((f) => f.item_code === line.item_code)
      if (fav && fav.is_stock_item) fav.actual_qty = (Number(fav.actual_qty) || 0) - (Number(line.qty) || 0)
    }
  } else if (name === 'applyLiveUpdate') {
    const snapshot = args[0] || {}, rows = new Map((snapshot.items || []).map(row => [row.item_code, row]))
    favourites.value = favourites.value.filter(item => !(snapshot.removed || []).includes(item.item_code))
    for (const fav of favourites.value) {
      const row = rows.get(fav.item_code)
      if (row) Object.assign(fav, row)
    }
  }
})

async function toggleFavourites() {
  showFavourites.value = !showFavourites.value
  showStoreFavorites.value = false
  showBundles.value = false
  if (showFavourites.value && !favourites.value.length) await loadFavourites()
}

function askForContact() {
  setDisplayMode('live')
  if (!cart.lines.length) displayReceipt.value = null
  requestDisplayContact(cart.lines.length ? 'overlay' : 'welcome')
}

async function loadFavourites() {
  favLoading.value = true
  try {
    const res = await call('esafepos.api.catalog.get_quick_keys', {
      pos_profile: session.posProfile,
    })
    favourites.value = res.items || []
  } catch (e) {
    session.notify(e.message, true)
  } finally {
    favLoading.value = false
  }
}

async function addBundleToCart(bundle) {
  try {
    await cart.addBundle(bundle)
    session.notify(t('{title} added to cart', { title: bundle.title }))
  } catch (e) {
    session.notify(e.message, true)
  }
}

async function sellBundleLoose(bundle) {
  try {
    const code = bundle.items[0].item_code
    let item = catalog.items.find((row) => row.item_code === code)
      || (await getCatalogItems([code]))[0]
    if (!session.offline) {
      const result = await call('esafepos.api.catalog.resolve_scan', {
        pos_profile: session.posProfile, code,
        customer_group: cart.customer?.customer_group || null, app_type: cart.appType,
      })
      item = result.found ? result.item : null
    }
    if (!item) throw new Error(t('Item details are unavailable. Refresh the catalog online.'))
    inspectItem(item)
  } catch (error) {
    session.notify(error.message, true)
  }
}

async function onSearchEnter() {
  clearTimeout(scanTimer)
  // Was this entry SCANNED (fast burst) or typed? Capture before resetting the
  // guard, it's needed to enforce "scan only" on a serial entered here.
  const wasScan = scanGuard.isScan(catalog.search)
  scanGuard.reset()
  const term = catalog.search.trim()
  if (!term) return
  const profile = session.posProfile
  const options = scaleBarcodeOptions(session.settings)
  const scale = options && parseScaleBarcode(term, options)
  // Scanner fast path: barcodes and serial numbers resolve server-side
  if (!session.offline) {
    try {
      const result = await call('esafepos.api.catalog.resolve_scan', {
        pos_profile: session.posProfile,
        code: term,
        customer_group: cart.customer?.customer_group || null,
        app_type: cart.appType,
      }, { timeout: 4000 })
      if (profile !== session.posProfile || catalog.search.trim() !== term) return
      if (result.found) {
        // Scan-only: a serial TYPED into the search box must not bypass the rule
        // (same guard as the serial modal). A scanned serial (burst) is allowed.
        if (result.serial && session.settings.serial_scan_only && !wasScan) {
          session.notify(t('Manual entry is off. Scan the serial with the scanner.'), true)
          catalog.clearSearch()
          return
        }
        addToCart(result.item, result.serial, result.qty || 1)
        catalog.clearSearch()
        return
      }
      // A serial the server knows but cannot sell (already sold on a sale the
      // shift close has not booked yet): say why instead of "not found".
      if (result.message) {
        session.notify(result.message, true)
        catalog.clearSearch()
        return
      }
      if (scale) return
      const matches = await catalog.fetch()
      if (!session.offline) {
        if (catalog.search.trim() === term && matches?.length === 1) {
          addToCart(matches[0])
          catalog.clearSearch()
        }
        return
      }
    } catch (error) {
      if (!(error instanceof OfflineError)) { session.notify(error.message, true); return }
      session.markOffline()
    }
  }
  if (!await catalog.offlineCatalogReady()) {
    session.notify(t('Connect and run Send & sync to save products for this user and outlet.'), true)
    return
  }
  const matches = await searchCatalog(term, null, 2, '', options).catch(() => [])
  if (catalog.search.trim() !== term) return
  if (matches.length === 1 || (scale && matches.length)) {
    const item = matches[0]
    const exact = item.barcode === term || item.item_code === term
    addToCart(item, null, scale && !exact ? scale.weight : 1)
    catalog.clearSearch()
  }
}

async function parkSale() {
  if (parkBusy.value || !cart.lines.length) return
  parkBusy.value = true
  try {
    await cart.park(parkNote.value)
    parkOpen.value = false
    parkNote.value = ''
    session.notify(t('Sale parked'))
  } catch (e) {
    session.notify(e.message, true)
  } finally { parkBusy.value = false }
}

function onSaleDone(saleReceipt) {
  paymentOpen.value = false
  checkoutCompletion.value = true
  receipt.value = saleReceipt
}

function showReceipt(saleReceipt) {
  checkoutCompletion.value = false
  receipt.value = saleReceipt
}

async function createQuotation() {
  const native = silentPrinting(session)
  const tab = native ? null : window.open('about:blank', '_blank')
  if (!native && !tab) {
    session.notify(t('Allow pop-ups to open the quotation.'), true)
    return
  }
  try {
    const quote = await cart.createQuotation()
    if (native) {
      try { session.notify(t(printStatusMessage(await nativeDocument('Quotation', quote.name)))) }
      catch (error) { session.notify(t('Quotation saved. Printing needs attention: {error}', { error: error.message }), true) }
    } else tab.location.replace(`/printview?doctype=Quotation&name=${encodeURIComponent(quote.name)}&no_letterhead=0`)
    session.notify(t('Quotation {name} created', { name: quote.name }))
  } catch (e) {
    tab?.close()
    session.notify(e.message, true)
  }
}

async function createCustomerInvoice() {
  if (session.settings.salesperson_mode === 'Required' && session.salesPersons.length && !cart.salesPerson) {
    session.notify(t('Pick the salesperson first'), true)
    return
  }
  const native = silentPrinting(session)
  const tab = native ? null : window.open('about:blank', '_blank')
  if (!native && !tab) {
    session.notify(t('Allow pop-ups to open the invoice.'), true)
    return
  }
  try {
    const invoice = await cart.createCustomerInvoice()
    if (native) {
      try { session.notify(t(printStatusMessage(await nativeDocument('Sales Invoice', invoice.name)))) }
      catch (error) { session.notify(t('Invoice saved. Printing needs attention: {error}', { error: error.message }), true) }
    } else tab.location.replace(`/printview?doctype=Sales%20Invoice&name=${encodeURIComponent(invoice.name)}&no_letterhead=0`)
    session.notify(t('Sales Invoice {name} created', { name: invoice.name }))
  } catch (e) {
    tab?.close()
    session.notify(e.message, true)
  }
}

const passcodeOpen = ref(false)

function onPay() {
  // The server refuses it too (esafepos.api.salespeople.for_sale).
  if (session.settings.salesperson_mode === 'Required' && session.salesPersons.length && !cart.salesPerson) {
    session.notify(t('Pick the salesperson first'), true)
    return
  }
  if (cart.appType && cart.activeApp?.require_order_id && !cart.orderId.trim()) {
    session.notify(t('Enter the {channel} order ID first', { channel: cart.appType }), true)
    return
  }
  if (cart.needsDiscountApproval) {
    passcodeOpen.value = true
    return
  }
  displayContactRequest.value = null
  paymentOpen.value = true
}

function onDiscountApproved(result) {
  // Either a manager passcode or an approved discount-request name clears the
  // over-limit gate; the server re-checks whichever was used.
  if (result.passcode) cart.discountPasscode = result.passcode
  if (result.request) cart.discountRequest = result.request
  passcodeOpen.value = false
  displayContactRequest.value = null
  paymentOpen.value = true
}
</script>

<style scoped>
.shift-owner-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  background: rgba(226, 48, 48, 0.12);
  color: #c23434;
  font-weight: 700;
  font-size: 13px;
}
.exchange-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  flex: none;
  flex-wrap: wrap;
  margin-bottom: 10px;
  border: 1px solid var(--brand-soft);
  border-radius: var(--radius);
  background: var(--surface-2);
  color: var(--brand-dark);
  font-weight: 600;
  font-size: 13px;
}
.exchange-banner > span { flex: 1 1 260px; min-width: 0; overflow-wrap: anywhere; }
.exchange-banner .btn-sm { flex: none; color: inherit; text-decoration: underline; }
.sell {
  flex: 1;
  display: flex;
  min-width: 0;
}
.catalog {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 10px;
  min-width: 0;
}
.catalog-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.search-box {
  flex: 1 1 210px;
  min-width: 0;
  position: relative;
  display: flex;
  align-items: center;
}
.search-box > svg {
  position: absolute;
  inset-inline-start: 11px;
  width: 18px;
  height: 18px;
  color: var(--text-muted);
}
.search-box input {
  width: 100%;
  min-height: 38px;
  padding: 7px 34px 7px 35px;
  font-size: 14px;
  border-radius: 10px;
}
.search-box .clear {
  position: absolute;
  inset-inline-end: 6px;
  padding: 4px 8px;
}
.group-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  flex: 0 1 auto;
  min-width: 0;
}
.group-bar :deep(.search-select) { width: 168px; min-width: 0; }
.group-bar :deep(.search-select-trigger) { min-height: 38px; gap: 5px; padding-inline: 8px; }
.group-bar :deep(.search-select-menu) { width: clamp(165px, 42vw, 270px); }
.catalog-filter.active {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}
.sell-header-tool {
  display: inline-grid;
  place-items: center;
  width: var(--header-tool-size, 32px);
  height: var(--header-tool-size, 32px);
  flex: none;
  border-radius: 8px;
  background: rgba(255, 255, 255, .14);
  color: inherit;
}
.sell-header-tool:hover { background: rgba(255, 255, 255, .24); }
.sell-header-tool:has(.key-hint) { display: flex; align-items: center; justify-content: center; width: auto; min-width: 48px; padding-inline: 6px; gap: 2px; }
.catalog-view { position: relative; }
.catalog-view:focus-within { outline: 2px solid var(--brand-soft); outline-offset: 2px; }
.catalog-mode {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
@media (max-width: 900px) {
  .sell { flex-direction: column; overflow-y: auto; }
  .catalog { flex: 0 0 auto; min-height: 320px; max-height: 65vh; max-height: 65dvh; }
}
@media (max-width: 700px) {
  .catalog { padding: 8px; }
  .group-bar { flex: 1 1 100%; }
  .group-bar :deep(.search-select) { flex: 1 1 122px; width: auto; }
  .group-bar :deep(.search-select:last-child .search-select-menu) { inset-inline-start: auto; inset-inline-end: 0; }
}
.fav-grid {
  flex: 1;
  overflow-y: auto;
  margin-top: 10px;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px;
  align-content: start;
  padding-bottom: 20px;
}
.fav-card {
  padding: 16px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: start;
  border: 1px solid var(--border);
  transition: border-color 0.1s, transform 0.05s;
}
.fav-card:hover { border-color: var(--brand); }
.fav-card:active { transform: scale(0.98); }
.fav-name { font-weight: 700; font-size: 14px; }
.fav-price { font-weight: 800; font-size: 16px; color: var(--brand-dark); }
.bundle-grid {
  flex: 1;
  overflow-y: auto;
  margin-top: 10px;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
  gap: 12px;
  align-content: start;
  padding-bottom: 20px;
}
.bundle-card {
  padding: 14px 16px;
  border: 1.5px solid rgba(19, 167, 149, 0.35);
  display: flex;
  flex-direction: column;
}
.bundle-badge {
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.1em;
  color: var(--brand-dark);
}
.bundle-title { font-weight: 700; font-size: 15px; margin: 4px 0 8px; }
.bundle-list {
  margin: 0 0 10px;
  padding-left: 18px;
  font-size: 12.5px;
  color: var(--text-muted);
  flex: 1;
}
.bundle-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.bundle-price { font-weight: 800; font-size: 16px; color: var(--brand-dark); }
.bundle-loose { margin-top: 10px; }
</style>

<style scoped>
.speed-add-modal { padding: 24px; width: min(460px, calc(100vw - 32px)); }
.speed-add-modal .field { margin-bottom: 16px; }
.speed-add-modal p { margin: 12px 0 20px; }
</style>
