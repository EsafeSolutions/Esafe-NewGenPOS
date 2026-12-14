// Real expiry components against deterministic API fixtures; no bench writes.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright')
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><main id="app"></main><script type="module">
import { createApp, ref } from 'vue/dist/vue.esm-bundler.js'
import { createPinia } from 'pinia'
import StockExpiry from '/src/components/StockExpiry.vue'
import BatchPicker from '/src/components/BatchPicker.vue'
import WarehouseReceipt from '/src/components/WarehouseReceipt.vue'
import { useSessionStore } from '/src/stores/session'
import '/src/styles.css'
const app = createApp({components:{StockExpiry,BatchPicker,WarehouseReceipt}, setup(){
 const session=useSessionStore(); session.posProfile='Till'; session.user='manager@example.com'; session.offline=false;
 window.expirySession=session;
 return {batch:ref(''), stock:{rows:[{warehouse:'Main Stores',actual_qty:42}],has_batch_no:1,stock_uom:'Nos',currency:'LKR'}}
}, template:'<div style="padding:16px;max-width:1200px;margin:auto;display:grid;gap:24px"><StockExpiry/><section class="card"><h2>Sale batch</h2><BatchPicker id="test-batch" item-code="MILK" v-model="batch"/><output>{{batch}}</output></section><section class="card"><WarehouseReceipt item-code="MILK" :stock="stock"/></section></div>'})
app.use(createPinia());app.mount('#app')
</script></body></html>`
const server = await createServer({ base: '/', server: { host: '127.0.0.1', port: 0 }, plugins: [{
  name: 'expiry-check-fixture',
  resolveId(id) { if (id === '/expiry-fixture.js') return '\0expiry-fixture.js' },
  load(id) { if (id === '\0expiry-fixture.js') return html.match(/<script type="module">([\s\S]*?)<\/script>/)[1] },
  configureServer(server) {
    server.middlewares.use(async (req, res, next) => {
      if (req.url !== '/__expiry_fixture') return next()
      res.setHeader('Content-Type', 'text/html')
      res.end(await server.transformIndexHtml(req.url, html.replace(/<script type="module">[\s\S]*?<\/script>/, '<script type="module" src="/expiry-fixture.js"></script>')))
    })
  },
}] })
let browser
try {
  await server.listen()
  const port = server.httpServer.address().port
  browser = await chromium.launch({ channel: 'chrome', headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } })
  const errors = []
  page.on('pageerror', e => { errors.push(e.message); console.error('Browser error:', e.message) })
  page.on('console', message => { if (message.type() === 'error') console.error('Browser console:', message.text()) })
  page.on('requestfailed', req => console.error('Request failed:', req.url(), req.failure()?.errorText))
  await page.route('**/api/method/**', async route => {
    const url = route.request().url(), args = route.request().postDataJSON()
    let message = {}
    if (url.endsWith('expiry.stock_expiry')) message = { as_of: '2026-12-13', warning_days: args.warning_days, next_start: args.start ? null : 100, rows: args.start ? [] : [
      {name:'LOT-001',item:'MILK',warehouse:'Main Stores',qty:8,manufacturing_date:'2026-11-01',expiry_date:'2026-12-12',status:'Expired'},
      {name:'LOT-002',item:'MILK',warehouse:'Main Stores',qty:14,manufacturing_date:'2026-12-01',expiry_date:'2026-12-20',status:'Expiring soon'},
      {name:'LOT-003',item:'YOGURT',warehouse:'Cold Room',qty:20,manufacturing_date:'2026-12-10',expiry_date:'2027-02-01',status:'Valid'},
    ] }
    if (url.endsWith('expiry.sale_batches')) message = [{name:'LOT-002',qty:14,expiry_date:'2026-12-20'}, {name:'LOT-004',qty:30,expiry_date:'2027-01-20'}]
    await route.fulfill({ json: { message } })
  })
  await page.goto(`http://127.0.0.1:${port}/__expiry_fixture`)
  await page.getByText('LOT-001', { exact: true }).waitFor({timeout:15000}).catch(async e => { console.error(await page.locator('body').innerText()); throw e })
  assert.equal(await page.locator('tbody tr').count(), 3)
  await page.locator('output').filter({ hasText: 'LOT-002' }).waitFor()
  await page.getByLabel('Status', { exact: true }).selectOption('Expired')
  assert.equal(await page.locator('tbody tr').count(), 1)
  await page.getByLabel('Status', { exact: true }).selectOption('')
  await page.getByLabel('Stock batch', { exact: true }).selectOption('LOT-004')
  assert.equal(await page.locator('output').textContent(), 'LOT-004')
  const directory = new URL('../docs/screenshots/stock-expiry/', import.meta.url)
  await mkdir(directory, { recursive: true })
  await page.screenshot({path: fileURLToPath(new URL('desktop.png', directory)), fullPage:true})
  await page.setViewportSize({width:390,height:844})
  await page.screenshot({path: fileURLToPath(new URL('mobile.png', directory)), fullPage:true})
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Mobile page must not overflow')
  await page.getByRole('button', {name:'Load more batches'}).click()
  await page.getByRole('button', {name:'Load more batches'}).waitFor({state:'detached'})
  await page.evaluate(() => {window.expirySession.offline=true})
  await page.getByText('Batch stock requires a connection.').waitFor()
  assert.equal(await page.getByLabel('Stock batch', {exact:true}).isDisabled(), true)
  assert.deepEqual(errors, [])
  console.log('Expiry components: filters, pagination, FEFO suggestion, batch selection, offline controls and desktop/mobile layout passed.')
} finally {
  await browser?.close()
  await server.close()
}
