// Real Vue components with held server responses; no live sales or printers.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url))
const out = path.resolve(root, '../docs/screenshots/processing')
await mkdir(out, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp,h,reactive} from 'vue'; import {createPinia} from 'pinia';
import PaymentOverlay from '/src/components/PaymentOverlay.vue'; import ShiftClosingHelp from '/src/components/ShiftClosingHelp.vue'; import OperationStatus from '/src/components/OperationStatus.vue';
import {useSessionStore} from '/src/stores/session.js'; import {useCartStore} from '/src/stores/cart.js'; import {call} from '/src/api.js';
import {processingOperations,beginOperation,withOperation} from '/src/processing.js'; import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),cart=useCartStore(pinia);
session.user='fixture';session.currency='LKR';session.company='Shop';session.posProfile='Till';session.settings={};session.permissions={};session.paymentModes=[{mode_of_payment:'Cash',type:'Cash',default:1}];session.notify=()=>{};
cart.lines=[{item_code:'A',item_name:'Paddy',qty:1,price:280}];cart.quote=async()=>({payable:280,currency:'LKR',rate:1,foreign:false,blocked_modes:{}});
const state=reactive({payment:false,shift:false,jobs:[],closing:{status:'Closing',closing_status:'Queued',closing_error:''}});
const app=createApp({render:()=>h('main',{style:'max-width:900px;margin:30px auto;padding:16px'},[
h('h1','ESAFE POS'),h('p','Processing feedback'),state.payment?h(PaymentOverlay):null,state.shift?h(ShiftClosingHelp,{state:state.closing,sessionName:'REG-0129',manager:false}):null,h(OperationStatus,{jobs:state.jobs})])}).use(pinia);app.mount('#app');
window.test={state,cart,session,call,processingOperations,beginOperation,withOperation,app};
</script></body></html>`
const server = await createServer({ root, base: '/', server: { host: '127.0.0.1', port: 0, open: false }, plugins: [{ name: 'processing-check', configureServer(s) {
  s.middlewares.use('/processing-check.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/processing-check.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const routes = new Map(), errors = []
let csrfRequests = 0
page.on('pageerror', error => errors.push(error.message))
await page.route('https://fonts.googleapis.com/**', route => route.abort())
await page.route('https://fonts.gstatic.com/**', route => route.abort())
await page.route('**/pos', route => route.fulfill({ contentType: 'text/html', body: '<script>csrf_token="fixture-refreshed"</script>' }))
await page.route('**/api/method/**', route => {
  const method = route.request().url().split('/').pop()
  if (method === 'esafepos.api.fixture.csrf' && ++csrfRequests === 1) return route.fulfill({ status: 403, json: { exc_type: 'CSRFTokenError' } })
  if (/fixture|closing_entry_status|submit_sale|close_register/.test(method)) routes.set(method, route)
  else return route.fulfill({ json: { message: {} } })
})
async function start(method, options = {}) {
  await page.evaluate(({method,options}) => { window.requestResult = ''; window.test.call(method, {}, options).then(() => { window.requestResult = 'ok' }).catch(e => { window.requestResult = e.message }) }, {method,options})
  await page.waitForFunction(() => window.test.processingOperations.length > 0)
}
async function finish(method, payload = { message: {} }, status = 200) {
  assert.ok(routes.has(method), `Request reached API: ${method}`)
  const route = routes.get(method); routes.delete(method)
  await route.fulfill({ status, json: payload })
}
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/processing-check.html`, { waitUntil: 'domcontentloaded' })
  await page.waitForFunction(() => window.test)
  await page.evaluate(() => { window.test.state.payment=true;window.test.cart.submitting=true })
  const sale = page.getByRole('progressbar', { name: 'Completing sale…', exact: true })
  await sale.waitFor()
  assert.equal(await sale.getAttribute('aria-valuenow'), null, 'no invented percentage')
  assert.equal(await page.getByRole('button', { name: 'Back to sale', exact: false }).isDisabled(), true)
  await page.screenshot({ path: path.join(out, 'sale-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: path.join(out, 'sale-mobile.png'), fullPage: true })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.evaluate(() => { window.test.cart.submitting=false;window.test.state.payment=false })
  await start('esafepos.api.sales.submit_sale')
  await page.getByRole('progressbar', { name: 'Completing sale…', exact: true }).waitFor()
  await start('esafepos.api.fixture.save_changes')
  await page.waitForFunction(() => window.test.processingOperations.length === 2)
  await finish('esafepos.api.sales.submit_sale')
  await page.getByRole('progressbar', { name: 'Saving changes…', exact: true }).waitFor()
  await finish('esafepos.api.fixture.save_changes', { exception: 'ValidationError: Fixture refused' }, 417)
  await page.waitForFunction(() => window.test.processingOperations.length === 0 && window.requestResult.includes('Fixture refused'))
  await page.locator('.operation-topline').waitFor({ state: 'detached' })
  assert.equal(await page.locator('.operation-status').count(), 0, 'no floating card obscures the till')
  await page.evaluate(() => { window.test.state.shift=true })
  await start('esafepos.api.register.close_register')
  await page.getByRole('progressbar', { name: 'Processing shift closing…', exact: true }).waitFor()
  await finish('esafepos.api.register.close_register', { message: { status: 'Closing', closing_status: 'Queued' } })
  await page.waitForFunction(() => window.test.processingOperations.length === 0)
  await page.getByRole('progressbar', { name: 'Posting shift sales…' }).waitFor()
  await page.screenshot({ path: path.join(out, 'shift-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.screenshot({ path: path.join(out, 'shift-desktop.png'), fullPage: true })
  await page.evaluate(() => { window.test.state.closing.closing_status='Failed';window.test.state.closing.closing_error='Item 10174 is disabled' })
  await page.getByRole('progressbar', { name: 'Posting shift sales…' }).waitFor({ state: 'detached' })
  await page.evaluate(() => { window.test.state.shift=false;window.test.state.jobs=[{key:'job',role:'receipt',state:'queued',createdAt:Date.now()-20000}] })
  const print = page.getByRole('progressbar', { name: 'Print job in progress…' })
  await print.waitFor()
  await page.screenshot({ path: path.join(out, 'printing-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(out, 'printing-mobile.png'), fullPage: true })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  assert.equal(await print.locator('span').evaluate(el => getComputedStyle(el).animationName), 'none')
  await page.evaluate(() => { window.test.state.jobs[0].state='unknown' })
  await print.waitFor({ state: 'detached' })
  await page.evaluate(() => { window.test.state.jobs[0].state='completed' })
  assert.equal(await print.count(), 0)
  await page.evaluate(() => { window.test.call('esafepos.api.register.closing_entry_status').catch(()=>{}) })
  await page.waitForFunction(() => window.test.processingOperations.length === 0)
  await page.waitForTimeout(750)
  assert.equal(await page.locator('.operation-topline').count(), 0, 'background polling stays quiet')
  await finish('esafepos.api.register.closing_entry_status')
  await start('esafepos.api.fixture.csrf')
  await page.waitForFunction(() => window.csrf_token === 'fixture-refreshed')
  await page.waitForTimeout(300)
  assert.equal(await page.evaluate(() => window.test.processingOperations.length), 1, 'CSRF retry retains one progress entry')
  assert.equal(csrfRequests, 2)
  await finish('esafepos.api.fixture.csrf')
  await page.waitForFunction(() => window.test.processingOperations.length === 0)
  await start('esafepos.api.fixture.slow_request', { timeout: 800 })
  await page.waitForFunction(() => window.test.processingOperations.length === 0 && window.requestResult.includes('No connection'))
  await page.evaluate(async () => {
    try { await window.test.withOperation('Preparing print job…', async()=>{throw new Error('Preparation failed')}) } catch {}
    if(window.test.processingOperations.length) throw new Error('Progress was not cleared after print failure')
  })
  assert.deepEqual(errors, [])
  console.log('Processing checks passed: sale dialog, concurrent API completion/error/timeout, quiet polling, queued shift, print states, reduced motion, desktop/mobile.')
} catch (error) { console.error(error); process.exitCode = 1 }
finally { await browser.close(); await server.close() }
