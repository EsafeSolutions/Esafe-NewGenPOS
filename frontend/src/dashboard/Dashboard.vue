<template>
  <div class="dashboard">
    <header><a href="/dashboard">ESAFE Dashboard</a><button class="refresh" aria-label="Refresh dashboard" :disabled="loading" @click="load">↻</button></header>
    <main>
      <h1>Sales overview</h1>
      <p class="intro">Your business, at a glance.</p>
      <form v-if="config" @submit.prevent="load">
        <label class="sr-only" for="scope">Company or register</label>
        <select id="scope" v-model="scope" :disabled="loading" @change="load">
          <optgroup label="All accessible registers in company"><option v-for="c in config.companies" :key="c" :value="'company:' + c">{{ c }} · all registers</option></optgroup>
          <optgroup label="One register"><option v-for="p in config.profiles" :key="p.name" :value="'profile:' + p.name">{{ p.name }}</option></optgroup>
        </select>
        <div class="periods" role="group" aria-label="Report period"><button v-for="p in periods" :key="p.key" :aria-pressed="period === p.key" :disabled="loading" @click="period = p.key; load()" type="button">{{ p.label }}</button></div>
      </form>
      <div v-if="loading" role="status" class="notice">Loading sales overview…</div>
      <div v-if="error" role="alert" class="notice error"><p>{{ error }}</p><a v-if="signIn" href="/login?redirect-to=/dashboard">Sign in</a><button v-else @click="load">Try again</button></div>
      <template v-if="report && !loading && !error">
        <p class="updated">{{ report.from_date }}<template v-if="report.from_date !== report.to_date"> – {{ report.to_date }}</template> · Updated {{ updated }}</p>
        <section class="total" aria-label="Total sales"><span>Total sales · {{ report.currency }}</span><strong>{{ money(report.totals.total) }}</strong><small>Including tax, after returns</small></section>
        <div class="metrics">
          <section><span>Sales · {{ report.totals.sales }} receipts</span><strong>{{ money(report.totals.sales_total) }}</strong></section>
          <section><span>Returns · {{ report.totals.returns }} receipts</span><strong>{{ money(report.totals.returns_total) }}</strong></section>
          <section><span>Average sale</span><strong>{{ money(report.totals.average_sale) }}</strong></section>
          <section><span>Items sold, net</span><strong>{{ number(report.totals.items_sold) }}</strong></section>
        </div>
        <section class="activity"><h2>Sales activity</h2><p v-if="!report.series.length" class="empty">No sales in this period.</p>
          <div v-else class="chart" role="img" :aria-label="chartLabel"><div v-for="s in report.series" :key="s.key" class="column"><div class="bar-space"><div class="bar" :class="{ negative: s.total < 0 }" :style="{ height: Math.max(2, Math.abs(s.total) / maximum * 100) + '%' }" :title="`${s.key}: ${money(s.total)}`"></div></div><span>{{ report.by === 'hour' ? s.key + ':00' : s.key.slice(5) }}</span></div></div>
          <details v-if="report.series.length"><summary>View activity figures</summary><table><caption class="sr-only">Sales activity in {{ report.currency }}</caption><thead><tr><th scope="col">{{ report.by === 'hour' ? 'Hour' : 'Date' }}</th><th scope="col">Total sales</th></tr></thead><tbody><tr v-for="s in report.series" :key="s.key"><th scope="row">{{ s.key }}</th><td>{{ money(s.total) }}</td></tr></tbody></table></details>
        </section>
        <section class="payments"><h2>Payment methods</h2><p v-if="!report.payments.length" class="empty">No payments in this period.</p><div v-for="p in report.payments" :key="p.mode_of_payment" class="payment"><span>{{ p.mode_of_payment }}</span><strong>{{ money(p.amount) }}</strong></div><small>Amounts in {{ report.currency }}, after change.</small></section>
      </template>
      <section class="install" v-if="!standalone"><button class="primary" @click="install">↓ &nbsp; Install dashboard</button><div v-if="installHelp" class="notice" role="status">{{ installHelp }}</div></section>
      <footer><a href="/pos">Open POS</a><span>Online reports · ESAFE POS</span></footer>
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'

const config = ref(null), scope = ref(''), period = ref('today'), report = ref(null)
const loading = ref(false), error = ref(''), signIn = ref(false), updated = ref(''), installHelp = ref('')
const standalone = ref(window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true)
const periods = [{ key: 'today', label: 'Today' }, { key: 'week', label: '7 days' }, { key: 'month', label: 'Month' }]
let promptEvent = null, controller = null
const number = value => Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })
const money = value => Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const maximum = computed(() => Math.max(1, ...report.value.series.map(s => Math.abs(s.total))))
const chartLabel = computed(() => `Sales activity in ${report.value.currency}. ${report.value.series.map(s => `${s.key}: ${money(s.total)}`).join('; ')}`)

async function get(method, params = {}) {
  const response = await fetch(`/api/method/esafepos.api.${method}?${new URLSearchParams(params)}`, { credentials: 'same-origin', cache: 'no-store', signal: controller.signal })
  if (response.status === 401 || response.status === 403) {
    signIn.value = response.status === 401
    throw new Error(signIn.value ? 'Your session has expired. Sign in to view the dashboard.' : 'Your account cannot view these sales reports. Ask a manager to review your report access.')
  }
  if (!response.ok) throw new Error('The server could not load this report. Please try again.')
  const result = await response.json()
  if (result.exc || !result.message) throw new Error('The server did not return a sales report.')
  return result.message
}

async function load() {
  if (loading.value) return
  loading.value = true; error.value = ''; report.value = null; signIn.value = false
  controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 20000)
  try {
    // Refresh site date and permissions every time; never use the phone's date.
    config.value = await get('dashboard.bootstrap')
    const scopes = [...config.value.companies.map(c => 'company:' + c), ...config.value.profiles.map(p => 'profile:' + p.name)]
    if (!scopes.includes(scope.value)) scope.value = scopes[0] || ''
    if (!scope.value) throw new Error('There are no accessible registers. Ask a manager to assign report access.')
    const end = config.value.today
    const date = new Date(end + 'T00:00:00Z')
    if (period.value === 'week') date.setUTCDate(date.getUTCDate() - 6)
    if (period.value === 'month') date.setUTCDate(1)
    const company = scope.value.startsWith('company:')
    report.value = await get('reports.sales_summary', { from_date: date.toISOString().slice(0, 10), to_date: end, [company ? 'company' : 'pos_profile']: scope.value.slice(8) })
    updated.value = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch (e) {
    error.value = navigator.onLine === false ? 'You are offline. Connect to load current sales reports.' : e.name === 'AbortError' ? 'The server took too long to respond. Please try again.' : e.message
  } finally { clearTimeout(timeout); loading.value = false }
}
function captureInstall(event) { event.preventDefault(); promptEvent = event }
function installed() { standalone.value = true; promptEvent = null }
async function install() {
  if (promptEvent) {
    const event = promptEvent; promptEvent = null
    try { await event.prompt(); await event.userChoice } catch { installHelp.value = 'Open your browser menu and choose Install app or Add to Home Screen.' }
  } else {
    installHelp.value = /iPad|iPhone|iPod/.test(navigator.userAgent) ? 'In Safari, tap Share, then Add to Home Screen and Add.' : 'Open your browser menu and choose Install app or Add to Home Screen. Installation requires HTTPS and a supported browser.'
  }
}
onMounted(() => {
  window.addEventListener('beforeinstallprompt', captureInstall)
  window.addEventListener('appinstalled', installed)
  if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/dashboard-sw.js', { scope: '/dashboard', updateViaCache: 'none' }).catch(() => {})
  load()
})
onUnmounted(() => { controller?.abort(); window.removeEventListener('beforeinstallprompt', captureInstall); window.removeEventListener('appinstalled', installed) })
</script>

<style>
:root{--text:#10254b;--muted:#68778d;--border:#dfe8eb;--surface:#fff;--blue:#154f8d;--radius:10px;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--text);background:var(--surface);font-synthesis:none}
*{box-sizing:border-box}body{margin:0}button,select{font:inherit;color:inherit}button,a,select{-webkit-tap-highlight-color:transparent}button{cursor:pointer;transition:background .14s ease}button:disabled{opacity:.5;cursor:wait}button:hover:not(:disabled){background:#edf2f3}button:active:not(:disabled){transform:translateY(1px)}:focus-visible{outline:3px solid #13a795;outline-offset:3px}a{color:var(--blue)}.dashboard{max-width:960px;margin:auto;padding:0 24px}header{display:flex;align-items:center;justify-content:space-between;min-height:80px;border-bottom:1px solid var(--border)}header a{font-weight:750;text-decoration:none;color:var(--text);font-size:20px;letter-spacing:-.7px}.refresh{border:0;background:transparent;font-size:34px;width:44px;height:44px;line-height:1}main{padding-top:28px}h1{font-size:30px;letter-spacing:-1px;margin:0 0 6px;line-height:1.15}.intro{margin:0 0 24px;color:var(--muted);font-size:17px}select{width:100%;height:48px;background:white;border:1px solid var(--border);border-radius:var(--radius);padding:0 12px}.periods{display:flex;margin:12px 0 20px;border:1px solid var(--border);border-radius:var(--radius);overflow:hidden}.periods button{flex:1;min-height:44px;background:white;border:0;border-right:1px solid var(--border);font-weight:600}.periods button:last-child{border-right:0}.periods button[aria-pressed=true]{background:var(--text);color:white}.updated{font-size:12px;color:var(--muted);margin:0 0 12px}section{border:1px solid var(--border);border-radius:var(--radius);padding:20px;margin-bottom:16px}section span{color:var(--muted);font-size:14px}.total strong{display:block;font-size:42px;letter-spacing:-1.8px;margin:8px 0;overflow-wrap:anywhere}small{font-size:12px;color:var(--muted)}.metrics{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px}.metrics section{margin:0;padding:16px;min-width:0}.metrics strong{display:block;font-size:24px;margin-top:6px;letter-spacing:-.6px;overflow-wrap:anywhere}h2{font-size:20px;letter-spacing:-.5px;margin:0 0 20px}.chart{display:flex;gap:8px;overflow-x:auto;padding-bottom:8px}.column{flex:1;min-width:32px;text-align:center}.bar-space{height:150px;display:flex;align-items:flex-end;border-bottom:1px solid var(--border)}.bar{background:var(--blue);width:100%;max-width:56px;margin:auto auto 0;border-radius:2px 2px 0 0}.bar.negative{background:#e0413f}.column span{display:block;font-size:10px;margin-top:8px;white-space:nowrap}.payment{display:flex;gap:12px;justify-content:space-between;padding:16px 0;border-bottom:1px solid var(--border)}.payment span{color:var(--text);font-size:16px}.payment strong{text-align:right;overflow-wrap:anywhere}.payments small{display:block;margin-top:12px}.install{padding:0;border:0;margin-top:24px}.primary{width:100%;min-height:50px;border:0;border-radius:var(--radius);background:var(--text);color:white;font-weight:650;font-size:16px}.primary:hover:not(:disabled){background:var(--blue)}.notice{padding:16px;background:#f2f5f8;border-radius:var(--radius);margin:16px 0;line-height:1.6}.notice p{margin:0 0 8px}.notice button{padding:8px 14px;border:1px solid var(--border);border-radius:6px;background:white}.error{border-left:3px solid #e0413f}.empty{color:var(--muted);padding:24px 0}footer{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;padding:12px 0 calc(28px + env(safe-area-inset-bottom));font-size:12px;color:var(--muted)}details{margin-top:16px;font-size:13px}summary{cursor:pointer;min-height:30px}table{width:100%;border-collapse:collapse}td,th{padding:10px 0;text-align:left;border-bottom:1px solid var(--border)}td{text-align:right}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}@media(min-width:700px){main{padding-top:40px}.metrics{grid-template-columns:repeat(4,1fr)}.total strong{font-size:52px}.bar-space{height:210px}}@media(max-width:370px){.dashboard{padding:0 16px}.metrics strong{font-size:20px}}@media(prefers-reduced-motion:reduce){*{transition:none!important}button:active:not(:disabled){transform:none}}
</style>
