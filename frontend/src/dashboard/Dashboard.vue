<template>
  <div class="dashboard-app">
    <button class="skip-link" @click="mainElement?.focus()">Skip to dashboard</button>
    <header class="app-header">
      <a href="/dashboard" class="brand"><span class="brand-mark">E</span><span>ESAFE <span class="brand-light">Dashboard</span></span></a>
      <button class="icon-button" aria-label="Refresh dashboard" :disabled="loading" @click="load()"><Icon name="refresh" :size="23" /></button>
    </header>
    <main id="dashboard-main" ref="mainElement" tabindex="-1" :aria-busy="loading">
      <div v-if="insight" class="detail-heading"><button class="back-button" @click="back"><Icon name="return" :size="22" /><span>Back</span></button><button class="text-button" @click="openGuide(insight.startsWith('cheques') ? 'cheques' : 'expand')"><Icon name="help" /> Help</button></div>
      <form v-if="config" class="filters" aria-label="Dashboard filters" @submit.prevent="apply">
        <div class="scope-row" data-tour="scope"><label class="scope-select"><span class="sr-only">Company or register</span><Icon name="store" :size="18" /><select aria-label="Company or register" v-model="filters.scope" @change="filters.party = ''; filters.warehouse = ''; apply()"><optgroup label="Whole company · POS and ERP"><option v-for="c in config.companies" :key="c" :value="'company:' + c">{{ c }}</option></optgroup><optgroup label="One register"><option v-for="p in config.profiles" :key="p.name" :value="'profile:' + p.name">{{ p.name }}</option></optgroup></select></label><span class="live-state" :class="{ stale: error || loading }"><i />{{ error ? 'Unavailable' : loading ? 'Updating' : 'Live' }}</span></div>
        <div v-if="section !== 'items'" class="date-row" data-tour="dates"><label><span class="sr-only">Report period</span><select v-model="filters.period" @change="filters.period !== 'custom' && apply()"><option value="today">Today</option><option value="yesterday">Yesterday</option><option value="week">Last 7 days</option><option value="month">This month</option><option value="custom">Custom dates</option></select></label><button type="button" class="date-caption" @click="filters.period = 'custom'">{{ filters.from_date }}<template v-if="filters.to_date !== filters.from_date"> — {{ filters.to_date }}</template><Icon name="chevron-down" :size="14" /></button></div>
        <div v-if="section !== 'items' && filters.period === 'custom'" class="custom-dates"><label>From<input v-model="filters.from_date" type="date" required /></label><label>To<input v-model="filters.to_date" type="date" required /></label><button class="primary-button">Apply dates</button></div>
        <div v-if="!insight" class="section-switches" aria-label="Dashboard sections" data-tour="sections"><button v-for="s in visibleSections" :key="s.key" type="button" :aria-current="section === s.key ? 'page' : undefined" @click="changeSection(s.key)"><Icon :name="s.icon" :size="20" /><span>{{ s.label }}</span></button></div>
        <label v-if="data?.price_lists?.length" class="selling-price-filter">Stock selling price list<select v-model="filters.price_list" @change="apply()"><option value="">{{ data.price_list ? 'Default: ' + data.price_list : 'Choose a price list' }}</option><option v-for="p in data.price_lists" :key="p">{{ p }}</option></select></label>
        <div v-if="!insight && section !== 'stock' && section !== 'items'" class="source-switches" role="group" aria-label="Transaction source"><button v-for="s in [{ key: 'all', label: 'All POS + ERP' }, { key: 'pos', label: 'POS' }, { key: 'erp', label: 'ERP' }]" :key="s.key" type="button" :aria-pressed="filters.source === s.key" @click="filters.source = s.key; apply()">{{ s.label }}</button></div>
        <div v-if="section !== 'items' && (insight || showSearch || section === 'stock')" class="detail-filters">
          <label v-if="!isStockInsight && !isLedgerInsight">Source<select v-model="filters.source"><option value="all">All POS + ERP</option><option value="pos">POS</option><option value="erp">ERP</option></select></label>
          <label v-if="!isStockInsight">{{ partyLabel }}<input v-model="filters.party" :list="'dashboard-parties'" :placeholder="'All ' + partyLabel.toLowerCase()" /><datalist id="dashboard-parties"><option v-for="p in data?.parties || []" :key="p" :value="p" /></datalist></label>
          <label v-if="section === 'stock' || isStockInsight">Warehouse<select v-model="filters.warehouse"><option value="">All accessible warehouses</option><option v-for="wh in data?.warehouses || []" :key="wh">{{ wh }}</option></select></label>
          <label v-if="section === 'accounting' && isLedgerInsight">Account<select v-model="filters.account"><option value="">All accessible accounts</option><option v-for="account in data?.accounts || []" :key="account">{{ account }}</option></select></label>
          <label v-if="isCheque">Filter dates by<select v-model="filters.date_type"><option value="cheque_date">Cheque date</option><option :value="insight === 'cheques_given' ? 'issued_date' : 'received_date'">{{ insight === 'cheques_given' ? 'Issued date' : 'Received date' }}</option><option value="clearance_date">Cleared date</option></select></label>
          <label v-if="isCheque">Cheque timing<select v-model="filters.due"><option value="">All dates</option><option value="today">Due today</option><option value="upcoming">Upcoming</option><option value="past">Past date</option></select></label>
          <label v-if="!isStockInsight">Status<select v-model="filters.status"><option value="">All statuses</option><option v-for="s in statusOptions" :key="s">{{ s }}</option></select></label>
          <label class="search-field">Search<input ref="searchInput" v-model="filters.search" type="search" placeholder="Search this insight" /></label>
          <button class="primary-button" :disabled="loading">Apply filters</button>
          <button type="button" class="secondary-button" @click="resetFilters">Clear filters</button>
        </div>
      </form>
      <div class="page-title"><h1 tabindex="-1">{{ insight ? data?.detail?.title || insightTitle : title }}</h1><button class="text-button" aria-label="Help for this page" @click="openGuide(section)"><Icon name="help" /> <span class="help-label">Help</span></button></div>
      <p v-if="updated && !loading && !error" class="updated">Updated {{ updated }} · {{ data?.currency }}<span v-if="insight && data?.detail"> · {{ data.detail.total }} records</span></p>
      <div v-if="error" role="alert" class="notice error-notice"><strong>{{ error }}</strong><a v-if="expired" href="/login?redirect-to=/dashboard">Sign in</a><button v-else class="text-button" @click="load()">Try again</button></div>
      <ItemCheck v-if="config && config.access.stock && section === 'items' && !error" :scope="filters.scope" :revision="itemRevision" />
      <template v-if="data && !error">
        <template v-if="data.detail">
          <section class="insight-panel detail-summary" :class="data.detail.tone"><span>{{ data.detail.title }}</span><strong class="metric-value">{{ valueText(data.detail, data.currency) }}</strong><p class="panel-note">{{ data.detail.note }}</p></section>
          <ReportChart v-if="data.detail.chart" :rows="data.detail.rows" :currency="data.currency" :title="data.detail.title" />
          <ReportChart v-else-if="data.detail.series?.length" :rows="data.detail.series" :currency="data.currency" :title="data.detail.title" />
          <div v-if="isCheque && data.detail.cheque_totals?.length" class="cheque-totals"><section v-for="s in data.detail.cheque_totals" :key="s.label + s.currency" class="insight-panel"><span>{{ s.label }}</span><strong>{{ money(s.amount, s.currency) }}</strong><button class="text-button" :aria-label="`Expand ${s.label} cheques`" @click="filters.status = s.label; apply()">Expand <Icon name="detail" :size="13" /></button></section></div>
          <div v-if="data.detail.total" class="records-table"><table><caption class="sr-only">{{ data.detail.title }} filtered records</caption><thead><tr><th v-for="c in data.detail.columns" :key="c[0]" scope="col">{{ c[1] }}</th></tr></thead><tbody><tr v-for="(row, i) in data.detail.rows" :key="i"><td v-for="c in data.detail.columns" :key="c[0]" :data-label="c[1]"><a v-if="c[0] === 'name' && documentLink(row)" :href="documentLink(row)" target="_blank" rel="noopener" title="Open original record in ERP">{{ row.name }}</a><template v-else>{{ cellText(c[0], row[c[0]], data.currency, row) }}</template></td></tr></tbody></table></div>
          <p v-else class="empty-state large-empty">No records match these filters. Try another date range or clear your filters.</p>
          <div class="pagination"><span>Showing {{ data.detail.rows.length ? 1 : 0 }}–{{ data.detail.rows.length }} of {{ data.detail.total }}</span><button v-if="data.detail.has_more" class="secondary-button" :disabled="loading" @click="load(true)">Load more</button></div>
        </template>
        <template v-else>
          <div class="metric-grid"><InsightPanel v-for="p in metricPanels" :key="p.key" :panel="p" :currency="data.currency" metric @expand="expand" /></div>
          <div class="insight-grid"><InsightPanel v-for="p in listPanels" :key="p.key" :panel="p" :currency="data.currency" @expand="expand" /></div>
          <p v-if="!data.panels.length" class="empty-state">No insights are available for your current access.</p>
        </template>
        <p v-for="n in data.notices" :key="n" class="data-notice"><Icon name="help" :size="15" />{{ n }}</p>
      </template>
      <button class="learn-button" @click="openGuide(section)"><Icon name="folder-open" :size="20" /> Learn how to use this dashboard</button>
    </main>
    <nav class="bottom-nav" aria-label="App navigation"><button :class="{ selected: section === 'quick' && !insight && !moreOpen }" @click="home"><Icon name="store" :size="24" /><span>Home</span></button><button :class="{ selected: showSearch }" @click="search"><Icon name="search" :size="24" /><span>Search</span></button><a href="/pos"><Icon name="monitor" :size="24" /><span>POS</span></a><button :class="{ selected: moreOpen }" @click="moreOpen = true"><Icon name="menu" :size="24" /><span>More</span></button></nav>
    <dialog ref="moreDialog" class="app-dialog" @close="moreOpen = false" @click="closeOnBackdrop($event, moreDialog)"><div class="dialog-heading"><h2>More</h2><button class="icon-button" aria-label="Close More" @click="moreOpen = false"><Icon name="close" :size="22" /></button></div><AppThemePicker /><button class="menu-row" @click="moreOpen = false; openGuide(section)"><Icon name="help" />Learn how to use this dashboard</button><button class="menu-row" @click="moreOpen = false; tourStep = 0; openGuide(section)"><Icon name="detail" />Start guided tour</button><button v-if="!standalone" class="menu-row" @click="install"><Icon name="download" />Install dashboard</button><button class="menu-row" @click="moreOpen = false; load()"><Icon name="refresh" />Refresh insights</button><a class="menu-row" href="/pos#/settings"><Icon name="settings" />POS settings</a><a class="menu-row" href="/inventory-dashboard"><Icon name="grid" />Inventory adjustment tools</a><p v-if="installHelp" role="status" class="notice">{{ installHelp }}</p><p class="panel-note">Online insights · no transaction changes are made here.</p></dialog>
    <dialog ref="guideDialog" class="app-dialog guide-dialog" @close="guideOpen = false; tourStep = -1" @click="closeOnBackdrop($event, guideDialog)"><div class="dialog-heading"><h2>{{ tourStep >= 0 ? 'Dashboard walkthrough' : 'Learn how to use this dashboard' }}</h2><button class="icon-button" aria-label="Close guide" @click="guideOpen = false; tourStep = -1"><Icon name="close" :size="22" /></button></div><template v-if="tourStep >= 0"><p class="updated">Step {{ tourStep + 1 }} of {{ tour.length }}</p><h3>{{ tour[tourStep][0] }}</h3><p>{{ tour[tourStep][1] }}</p><div class="tour-actions"><button class="text-button" @click="tourStep = -1">Skip tour</button><button class="primary-button" @click="tourStep === tour.length - 1 ? tourStep = -1 : tourStep++">{{ tourStep === tour.length - 1 ? 'Finish' : 'Next' }}</button></div></template><template v-else><nav class="guide-topics" aria-label="Guide topics"><button v-for="(g, key) in guides" :key="key" :aria-pressed="guideTopic === key" @click="guideTopic = key">{{ g.title }}</button></nav><h3>{{ guides[guideTopic].title }}</h3><p>{{ guides[guideTopic].text }}</p><button class="primary-button" @click="tourStep = 0">Start guided tour</button></template></dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import InsightPanel from './InsightPanel.vue'
import ReportChart from './ReportChart.vue'
import ItemCheck from './ItemCheck.vue'
import { cellText, money, valueText } from './format'
import { guides, tour } from './guides'
import { useDashboard } from './useDashboard'
import AppThemePicker from '../components/AppThemePicker.vue'
import './dashboard.css'

const { config, data, loading, error, updated, expired, filters, section, insight, title, visibleSections, load, apply, changeSection, expand, back, itemRevision } = useDashboard()
const metricKeys = { quick: ['sales', 'returns', 'net_sales', 'items_sold', 'stock_selling_value'], buying: ['purchases', 'purchase_returns', 'net_purchases', 'payable'], selling: ['sales', 'returns', 'discounts', 'net_sales'], stock: ['available', 'out_of_stock', 'low_stock', 'valuation', 'stock_selling_value'], accounting: ['income', 'cost_of_goods', 'other_expenses', 'net_profit', 'receivable', 'payable', 'cash', 'bank'] }
const metricPanels = computed(() => (metricKeys[section.value] || []).map(key => data.value?.panels?.find(p => p.key === key)).filter(Boolean))
const listPanels = computed(() => {
  const preferred = section.value === 'quick' ? ['payments', 'sales_trend', 'available', 'out_of_stock', 'items_returned'] : section.value === 'stock' ? ['available', 'out_of_stock', 'movements', 'items_sold', 'items_returned'] : section.value === 'accounting' ? ['posted_gross_profit', 'expense_breakdown', 'cash', 'bank', 'receivable', 'payable', 'cheques_received', 'cheques_given', 'collections', 'supplier_payments', 'entries'] : []
  const panels = preferred.length ? data.value?.panels || [] : (data.value?.panels || []).filter(p => !metricKeys[section.value]?.includes(p.key))
  return preferred.length ? preferred.map(k => panels.find(p => p.key === k)).filter(Boolean) : panels
})
const insightTitle = computed(() => String(insight.value).replaceAll('_', ' '))
const isCheque = computed(() => insight.value.startsWith('cheques_'))
const isStockInsight = computed(() => (section.value === 'stock' && !insight.value) || ['available', 'out_of_stock', 'low_stock', 'valuation', 'movements', 'stock_selling_value'].includes(insight.value))
const isLedgerInsight = computed(() => ['cash', 'bank', 'entries', 'income', 'cost_of_goods', 'other_expenses', 'expense_breakdown', 'posted_gross_profit', 'net_profit'].includes(insight.value))
const partyLabel = computed(() => section.value === 'buying' || insight.value === 'cheques_given' || insight.value === 'payable' ? 'Suppliers' : section.value === 'accounting' ? 'Customer / supplier' : 'Customers')
const statusOptions = computed(() => isCheque.value ? ['Received', 'Deposited', 'Awaiting clearance', 'Cleared', 'Bounced', 'Returned', 'Cancelled', 'Returned / cancelled', 'Clearance not recorded'] : data.value?.statuses || [])
const mainElement = ref(null), showSearch = ref(false), searchInput = ref(null), moreOpen = ref(false), moreDialog = ref(null), guideOpen = ref(false), guideDialog = ref(null), guideTopic = ref('quick'), tourStep = ref(-1)
const standalone = ref(window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true), installHelp = ref('')
let promptEvent
function openGuide(key) { guideTopic.value = guides[key] ? key : section.value; guideOpen.value = true }
function closeOnBackdrop(event, dialog) { if (event.target === dialog) dialog.close() }
function documentLink(row) {
  const route = { 'Purchase Invoice': 'purchase-invoice', 'Sales Invoice': 'sales-invoice', 'POS Invoice': 'pos-invoice', 'Payment Entry': 'payment-entry', 'Journal Entry': 'journal-entry' }[row.doctype]
  return route && row.name ? `/app/${route}/${encodeURIComponent(row.name)}` : ''
}
watch(moreOpen, value => value ? moreDialog.value?.showModal() : moreDialog.value?.close())
watch(guideOpen, value => value ? guideDialog.value?.showModal() : guideDialog.value?.close())
function resetFilters() { Object.assign(filters, { party: '', search: '', warehouse: '', account: '', source: 'all', status: '', due: '', date_type: 'cheque_date' }); apply() }
function home() { moreOpen.value = false; showSearch.value = false; changeSection(visibleSections.value.find(s => s.key === 'quick')?.key || visibleSections.value[0]?.key || 'quick') }
async function search() { if (section.value === 'items') { document.querySelector('.item-check-search input')?.focus(); return } moreOpen.value = false; showSearch.value = true; await nextTick(); searchInput.value?.focus(); searchInput.value?.scrollIntoView({ block: 'center' }) }
function captureInstall(event) { event.preventDefault(); promptEvent = event }
function installed() { standalone.value = true; promptEvent = null }
async function install() {
  if (promptEvent) { const event = promptEvent; promptEvent = null; try { await event.prompt(); await event.userChoice; return } catch { /* Show platform instructions. */ } }
  installHelp.value = /iPad|iPhone|iPod/.test(navigator.userAgent) ? 'In Safari, tap Share, then Add to Home Screen and Add.' : 'Open your browser menu and choose Install app or Add to Home Screen. HTTPS and a supported browser are required.'
}
onMounted(() => { window.addEventListener('beforeinstallprompt', captureInstall); window.addEventListener('appinstalled', installed); if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/dashboard-sw.js', { scope: '/dashboard', updateViaCache: 'none' }).catch(() => {}) })
onUnmounted(() => { window.removeEventListener('beforeinstallprompt', captureInstall); window.removeEventListener('appinstalled', installed) })
</script>
