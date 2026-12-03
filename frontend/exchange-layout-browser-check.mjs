// Exchange layout and settlement screen checks; no live invoice/account writes.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url))
const output = path.join(root, '../docs/screenshots/exchange-recovery')
await mkdir(output, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="sell-header-tools"></div><div id="app" style="display:flex;height:calc(100dvh - 40px)"></div><script type="module">
import { createApp, h } from 'vue'; import { createPinia } from 'pinia'; import { createRouter, createMemoryHistory } from 'vue-router';
import SellView from '/src/views/SellView.vue'; import PaymentOverlay from '/src/components/PaymentOverlay.vue';
import { useSessionStore } from '/src/stores/session.js'; import { useCartStore } from '/src/stores/cart.js'; import { useCatalogStore } from '/src/stores/catalog.js';
import { setCurrency } from '/src/format.js'; import '/src/styles.css'; setCurrency('LKR');
const params=new URLSearchParams(location.search), pinia=createPinia(), session=useSessionStore(pinia), cart=useCartStore(pinia), catalog=useCatalogStore(pinia);
session.currency='LKR';session.company='Shop';session.posProfile='Showroom';session.priceList='Retail';session.registerSession={name:'REG-TEST'};
session.settings={enable_customer_display:0};session.paymentModes=[{mode_of_payment:'Cash',type:'Cash',default:1}];session.permissions={};session.notify=m=>console.log(m);
catalog.fetch=async()=>{};catalog.cacheFullCatalog=async()=>{};catalog.cacheCustomers=async()=>{};cart.reprice=async()=>{};
catalog.items=Array.from({length:18},(_,i)=>({item_code:'ITEM-'+i,item_name:'Replacement item '+i,stock_uom:'Nos',price_list_rate:990,price:990,actual_qty:10}));
cart.exchange={invoice:'ACC-PSINV-2026-00399',value:1790,items:{FLASK:1},reason:'Exchange',customer:null};
if(params.has('pay')) cart.lines=[{item_code:'ITEM-1',item_name:'Replacement item',qty:1,price:Number(params.get('price')||990)}];
window.cart=cart;const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:SellView}]});
createApp({render:()=>params.has('pay')?h(PaymentOverlay):h(SellView)}).use(pinia).use(router).mount('#app');
</script></body></html>`
const server = await createServer({ root, base: '/', cacheDir: 'node_modules/.vite-exchange-layout', server: { host: '127.0.0.1', port: 0, open: false, hmr: false }, plugins: [{ name: 'exchange-check', configureServer(s) {
  s.middlewares.use('/exchange-layout.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/exchange-layout.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1920, height: 940 } })
const errors = []
page.on('pageerror', e => errors.push(e.message))
let replacement = 990
await page.route('**/api/method/**', async route => {
  const name = route.request().url().split('/').pop()
  const message = name.endsWith('quote_exchange') ? { new_total: replacement, returned_value: 1790,
    due: Math.max(replacement - 1790, 0), refund: Math.max(1790 - replacement, 0), allowed_refund_modes: ['Cash', 'Store Credit'] } : []
  await route.fulfill({ json: { message } })
})
const url = `http://127.0.0.1:${server.httpServer.address().port}/exchange-layout.html`
const normalized = text => text.replace(/[\u2066-\u2069]/g, '').replace(/\s/g, ' ')
try {
  await page.goto(url)
  await page.locator('.exchange-banner').waitFor()
  const layout = await page.evaluate(() => ({
    banner: document.querySelector('.exchange-banner').getBoundingClientRect().toJSON(),
    catalog: document.querySelector('.catalog').getBoundingClientRect().toJSON(),
    nested: document.querySelector('.exchange-banner').parentElement.matches('.catalog'),
  }))
  assert.equal(layout.nested, true)
  assert.ok(layout.banner.height < 100, 'banner must be a short notice')
  assert.ok(layout.catalog.x < 50 && layout.catalog.width > 1000, 'catalogue must retain the available width')
  await page.screenshot({ path: path.join(output, 'exchange-catalog-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.ok(await page.locator('.exchange-banner').evaluate(el => el.offsetHeight) < 190)
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(output, 'exchange-catalog-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.goto(url + '?pay&price=990')
  await page.getByRole('button', { name: /Complete exchange, give back/ }).waitFor()
  await page.waitForFunction(() => !document.querySelector('.pay-body').inert)
  assert.equal((await page.locator('.due-label').innerText()).toLowerCase(), 'to give back')
  assert.equal(normalized(await page.locator('.due-value').innerText()), 'LKR 800.00')
  assert.equal(await page.getByLabel('Payment amount', { exact: true }).count(), 0)
  await page.screenshot({ path: path.join(output, 'exchange-refund-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.locator('dialog.pay-overlay').evaluate(el => el.scrollWidth <= el.clientWidth), true)
  await page.screenshot({ path: path.join(output, 'exchange-refund-mobile.png'), fullPage: true })
  replacement = 2200
  await page.goto(url + '?pay&price=2200')
  await page.waitForFunction(() => !document.querySelector('.pay-body').inert)
  assert.equal(await page.getByLabel('Payment amount', { exact: true }).inputValue(), '410')
  await page.getByRole('button', { name: 'Cash', exact: true }).click()
  assert.equal(await page.getByLabel('Payment amount', { exact: true }).inputValue(), '0', 'refill must use net due, not full replacement value')
  replacement = 1790
  await page.goto(url + '?pay&price=1790')
  await page.waitForFunction(() => !document.querySelector('.pay-body').inert)
  assert.equal((await page.locator('.due-label').innerText()).toLowerCase(), 'even exchange')
  assert.equal(await page.getByLabel('Payment amount', { exact: true }).count(), 0)
  assert.deepEqual(errors, [])
  console.log('Exchange checks passed: compact desktop/mobile banner, cheaper/equal/dearer settlements and correct net payment refill.')
} finally { await browser.close(); await server.close() }
