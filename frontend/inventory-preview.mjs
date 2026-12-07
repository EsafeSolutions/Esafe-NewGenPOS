// Synthetic browser-QA server. No ERPNext connection and no real stock writes.
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { createServer as createViteServer } from 'vite'

const root = resolve('../esafepos/public/pos')
const previews = new Map(), submitted = new Map()
let sellingValidation = 1, automaticPriceUpdates = 1
const rows = Array.from({ length: 55 }, (_, i) => ({
  item_code: ['RICE-25KG', 'UREA-50KG', 'SEED-CORN-10', 'SEED-RICE-20'][i] || `PRODUCT-${String(i + 1).padStart(3, '0')}`,
  item_name: ['Rice – Regular Milled (25 kg)', 'Urea Fertilizer (50 kg)', 'Hybrid Corn Seed (10 kg)', 'Rice Seed (20 kg)'][i] || `Farm supply ${i + 1}`,
  warehouse: i % 2 ? 'Agri Warehouse' : 'Main Warehouse', actual_qty: 20 + i,
  valuation_rate: i % 4 === 0 || i === 1 ? 0 : 100 + i * 10,
  stock_uom: 'Nos', selling_price: i === 3 ? null : 150 + i * 15, disabled: false, tracked: i === 2,
})).map(row => ({ ...row, stock_value: row.actual_qty * row.valuation_rate }))
const filtered = args => rows.filter(row => (!args.warehouse || row.warehouse === args.warehouse)
  && (!args.search || `${row.item_name} ${row.item_code}`.toLowerCase().includes(args.search.toLowerCase()))
  && (args.valuation === 'zero' ? row.valuation_rate === 0 : args.valuation === 'positive' ? row.valuation_rate > 0 : args.valuation === 'negative' ? row.valuation_rate < 0 : true))
const vite = await createViteServer({ configFile: false, define: { __ESAFEPOS_VERSION__: '"QA fixture"' }, plugins: [(await import('@vitejs/plugin-vue')).default()], server: { middlewareMode: true }, appType: 'custom', base: '/' })
const server = createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost')
  try {
    if (url.pathname.startsWith('/api/method/esafepos.api.inventory_dashboard.')) {
      res.setHeader('Content-Type', 'application/json')
      const referer = new URL(req.headers.referer || 'http://localhost')
      if (referer.searchParams.has('denied')) { res.writeHead(403); res.end('{}'); return }
      if (referer.searchParams.has('expired')) { res.writeHead(401); res.end('{}'); return }
      let args = Object.fromEntries(url.searchParams)
      if (req.method === 'POST') {
        let body = ''; for await (const chunk of req) body += chunk
        args = JSON.parse(body)
        if (req.headers['x-frappe-csrf-token'] !== 'fixture-token') { res.writeHead(403); res.end('{}'); return }
      }
      const method = url.pathname.split('.').pop()
      let result
      if (method === 'bootstrap') result = { profiles: ['Retail Register', 'Second Register'], today: '2026-12-07' }
      if (method === 'inventory') {
        const all = referer.searchParams.has('empty') ? [] : filtered(args)
        result = { rows: all.slice(Number(args.start || 0), Number(args.start || 0) + 50), has_more: all.length > Number(args.start || 0) + 50, page_size: 50,
          warehouses: ['Main Warehouse', 'Agri Warehouse'], company: 'ESAFE Retail Stores', currency: 'LKR', price_list: 'Standard Selling', price_currency: 'LKR', exchange_rate: 1, can_adjust: !referer.searchParams.has('readonly'), can_move: true }
      }
      if (method === 'movements') result = { rows: [{ name: 'SLE-1', posting_date: '2026-12-07', posting_time: '10:30:00', actual_qty: -5, qty_after_transaction: 20, valuation_rate: 105, stock_value: 2100, stock_value_difference: -525, voucher_type: 'Sales Invoice', voucher_no: 'INV-QA-001' }], has_more: false }
      if (method === 'preview') {
        if (referer.searchParams.has('closing-blocked') && Number(args.recover_closing) !== 1) {
          res.writeHead(417); res.end(JSON.stringify({ _server_messages: JSON.stringify([JSON.stringify({ message: 'Close the open shifts first: 8 items of this count are in sales not posted yet (ACC-PSINV-QA-001).' })]) })); return
        }
        const targets = args.filters ? filtered(args.filters) : args.rows
        const changes = [], skipped = []
        for (const row of targets) {
          const rate = args.basis === 'last_buying' ? 82.5 : args.basis === 'manual' ? Number(args.amount) : Number(row.selling_price) * Number(args.amount) / 100
          if (row.tracked || !rate) { skipped.push({ ...row, reason: row.tracked ? 'Serial/batch tracked item; review in ERPNext.' : 'No valid selling price.' }); continue }
          if (Math.abs(rate - row.valuation_rate) < .000001) continue
          const buying_source = args.basis === 'last_buying' ? { doctype: 'Purchase Invoice', name: 'PINV-QA-001', posting_date: '2026-12-05' } : null
          changes.push({ ...row, qty: row.actual_qty, old_rate: row.valuation_rate, new_rate: rate, difference: row.actual_qty * (rate - row.valuation_rate), buying_source })
        }
        const recovery = Number(args.recover_closing) === 1
          ? { posting_date: '2026-12-06', posting_time: '08:59:59', shifts: ['SHIFT-QA-FAILED'], invoices: ['ACC-PSINV-QA-001'], pairs: targets.map(row => [row.item_code, row.warehouse]) }
          : null
        result = { preview_id: crypto.randomUUID().replaceAll('-', ''), rows: changes, skipped, currency: 'LKR', difference: changes.reduce((sum, row) => sum + row.difference, 0), expires_in: 900, recovery }
        previews.set(result.preview_id, result)
      }
      if (method === 'apply') {
        const preview = previews.get(args.preview_id)
        if (referer.searchParams.has('stale')) {
          res.writeHead(417); res.end(JSON.stringify({ _server_messages: JSON.stringify([JSON.stringify({ message: 'Stock changed after preview. Refresh and preview again.' })]) })); return
        }
        if (!preview) { res.writeHead(417); res.end('{}'); return }
        const replayed = submitted.has(args.preview_id)
        if (!replayed) {
          for (const change of preview.rows) {
            const row = rows.find(row => row.item_code === change.item_code && row.warehouse === change.warehouse)
            row.valuation_rate = change.new_rate; row.stock_value = row.actual_qty * row.valuation_rate
          }
          submitted.set(args.preview_id, 'POS-VAL-QA-' + (submitted.size + 1))
        }
        result = { name: submitted.get(args.preview_id), docstatus: 1, replayed }
      }
      res.end(JSON.stringify({ message: result })); return
    }
    if (url.pathname.startsWith('/api/method/')) {
      res.setHeader('Content-Type', 'application/json')
      let body = ''; for await (const chunk of req) body += chunk
      const args = body ? JSON.parse(body) : {}
      const referer = new URL(req.headers.referer || 'http://localhost')
      const method = url.pathname.split('.').pop()
      const writable = !referer.searchParams.has('readonly')
      const priceUpdates = method.includes('price_update_policy')
      if (['selling_price_policy', 'price_update_policy', 'set_selling_price_policy', 'set_price_update_policy'].includes(method)) {
        if (method.startsWith('set_')) {
          if (!writable) { res.writeHead(403); res.end('{}'); return }
          if (Number(args.expected) !== (priceUpdates ? automaticPriceUpdates : sellingValidation) || referer.searchParams.has('stale')) {
            res.writeHead(417); res.end(JSON.stringify({ _server_messages: JSON.stringify([JSON.stringify({ message: 'This setting changed. Refresh and review it before saving.' })]) })); return
          }
          if (priceUpdates) automaticPriceUpdates = Number(args.enabled)
          else sellingValidation = Number(args.enabled)
        }
        res.end(JSON.stringify({ message: { enabled: priceUpdates ? automaticPriceUpdates : sellingValidation, can_write: writable, ...(priceUpdates ? { auto_insert_enabled: 1 } : {}) } })); return
      }
      let result = method.startsWith('list_') || method === 'get_index_health' ? [] : {}
      if (url.pathname.endsWith('esafepos.inter_company.status')) result = { pending: [], recent: [] }
      if (method === 'get_settings') result = { companies: ['ESAFE Retail Stores'], till_languages: ['en'], customer_form_fields: [] }
      res.end(JSON.stringify({ message: result })); return
    }
    if (url.pathname === '/inventory-dashboard') {
      res.setHeader('Content-Type', 'text/html')
      res.end((await readFile('../esafepos/www/inventory_dashboard.html', 'utf8')).replaceAll('{{ inventory_revision }}', 'fixture').replace('{{ csrf_token | tojson }}', '"fixture-token"')); return
    }
    if (url.pathname === '/pos-inventory-fixture') {
      const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0"><div id="app"></div><script>window.csrf_token='fixture-token'</script><script type="module">
import {createApp,h} from 'vue';import {createPinia} from 'pinia';import {createRouter,createWebHashHistory} from 'vue-router';import StockManagerView from '/src/views/StockManagerView.vue';import {useSessionStore} from '/src/stores/session';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);session.posProfile='Retail Register';session.user='fixture';session.permissions={inventory_dashboard:true};session.settings={};const router=createRouter({history:createWebHashHistory(),routes:[{path:'/items',component:StockManagerView}]});await router.replace('/items?section=valuation');createApp({render:()=>h('div',{style:'height:100vh;display:flex;flex-direction:column'},[h('header',{style:'background:#154f8d;color:white;padding:16px;font-weight:700'},'ESAFE POS'),h(StockManagerView)])}).use(pinia).use(router).mount('#app');
</script></body></html>`
      res.setHeader('Content-Type', 'text/html'); res.end(await vite.transformIndexHtml(url.pathname, html)); return
    }
    if (url.pathname === '/selling-settings-fixture') {
      const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0"><div id="app"></div><script>window.csrf_token='fixture-token'</script><script type="module">
import {createApp,h} from 'vue';import {createPinia} from 'pinia';import {createRouter,createWebHashHistory} from 'vue-router';import SettingsView from '/src/views/SettingsView.vue';import {useSessionStore} from '/src/stores/session';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);session.posProfile='Retail Register';session.user='fixture';session.company='ESAFE Retail Stores';session.permissions={settings:true,is_manager:true,manage_user_access:false,promotions:{read:true},cashback:{read:true},price_books:{read:true},bundles:{read:true}};session.settings={};const router=createRouter({history:createWebHashHistory(),routes:[{path:'/settings',component:SettingsView}]});await router.replace('/settings?section=selling');createApp({render:()=>h('div',{style:'height:100vh;display:flex;flex-direction:column'},[h('header',{style:'background:#154f8d;color:white;padding:16px;font-weight:700'},'ESAFE POS · Settings'),h(SettingsView)])}).use(pinia).use(router).mount('#app');
</script></body></html>`
      res.setHeader('Content-Type', 'text/html'); res.end(await vite.transformIndexHtml(url.pathname, html)); return
    }
    const name = url.pathname.replace('/assets/esafepos/pos/', '').replace(/^\//, '')
    if (/^(inventory-dashboard[\w.-]*|pos-icon[\w.-]*)$/.test(name)) {
      const types = { js: 'text/javascript', css: 'text/css', webmanifest: 'application/manifest+json', png: 'image/png', svg: 'image/svg+xml' }
      res.setHeader('Content-Type', types[name.split('.').pop()] || 'text/plain')
      if (name === 'inventory-dashboard-sw.js') res.setHeader('Service-Worker-Allowed', '/inventory-dashboard')
      res.end(await readFile(resolve(root, name))); return
    }
    vite.middlewares(req, res, () => { res.writeHead(404); res.end() })
  } catch (error) { console.error(error.message); res.writeHead(500); res.end() }
})
server.listen(0, '127.0.0.1', () => console.log(`Inventory QA: http://127.0.0.1:${server.address().port}/inventory-dashboard (also /pos-inventory-fixture, ?denied, ?empty, ?readonly, ?stale)`))
