// Checkout customer selection and inline display controls. No live ERP writes.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url))
const output = path.join(root, '../docs/screenshots/payment-tools')
await mkdir(output, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import { createApp, h } from 'vue'; import { createPinia } from 'pinia';
import PaymentOverlay from '/src/components/PaymentOverlay.vue'; import CustomerDisplayQuickBar from '/src/components/CustomerDisplayQuickBar.vue';
import { useSessionStore } from '/src/stores/session.js'; import { useCartStore } from '/src/stores/cart.js';
import { displayPresentation, displayPreviewOpen } from '/src/customerDisplay.js'; import { setCurrency } from '/src/format.js'; setCurrency('LKR'); import '/src/styles.css';
const pinia=createPinia(), session=useSessionStore(pinia), cart=useCartStore(pinia);
session.currency='LKR'; session.company='Shop'; session.posProfile='Showroom'; session.settings={enable_customer_display:1};
session.paymentModes=[{mode_of_payment:'Cash',type:'Cash',default:1}]; session.permissions={}; window.notices=[]; session.notify=m=>window.notices.push(m);
cart.lines=[{item_code:'PADDY',item_name:'Paddy',qty:1,price:300}]; cart.reprice=async()=>{ cart.lines[0].price=cart.customer ? 250 : 300 };
cart.quote=async()=>({payable:cart.customer?250:300,currency:'LKR',rate:1,foreign:false,blocked_modes:{}});
window.cart=cart;window.session=session;window.displayPresentation=displayPresentation;window.displayPreviewOpen=displayPreviewOpen;
createApp({render:()=>h('main',[h(CustomerDisplayQuickBar),h(PaymentOverlay,{onClose:()=>window.closed=true})])}).use(pinia).mount('#app');
</script></body></html>`
const server = await createServer({ root, base: '/', cacheDir: 'node_modules/.vite-payment-tools', server: { host: '127.0.0.1', port: 0, open: false }, plugins: [{ name: 'payment-tools', configureServer(s) {
  s.middlewares.use('/payment-tools.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/payment-tools.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const errors = [], calls = []
page.on('pageerror', e => errors.push(e.message))
await page.route('https://fonts.googleapis.com/**', route => route.abort())
await page.route('https://fonts.gstatic.com/**', route => route.abort())
await page.route('**/api/method/**', async route => {
  const method = route.request().url().split('/api/method/')[1]
  calls.push(method)
  let message = {}
  if (method.endsWith('search_customers')) message = [{ name: 'ALICE', customer_name: 'Alice Silva', customer_group: 'Individual' }]
  if (method.endsWith('get_wallet')) message = { loyalty_points: 0, store_credit: 50, cashback: 0 }
  if (method.endsWith('checkout_credit')) message = { enabled: 0, can_sell: 0 }
  if (method.endsWith('create_customer')) message = { name: 'BOB', customer_name: 'Bob Perera', customer_group: 'Individual' }
  await route.fulfill({ json: { message } })
})
const url = `http://127.0.0.1:${server.httpServer.address().port}/payment-tools.html`
try {
  await page.goto(url)
  const payment = page.locator('dialog.pay-overlay')
  const dueText = async () => (await payment.locator('.due-value').innerText()).replace(/[\u2066-\u2069]/g, '').replace(/\s/g, ' ')
  const customer = payment.getByRole('button', { name: 'Assign or add customer', exact: true })
  await customer.click()
  await payment.getByRole('button', { name: /Alice Silva/ }).click()
  await payment.getByRole('button', { name: 'Alice Silva', exact: true }).waitFor()
  await page.waitForFunction(() => window.cart.wallet?.store_credit === 50)
  assert.equal(await dueText(), 'LKR 250.00')
  await payment.getByRole('button', { name: 'Options', exact: true }).click()
  await payment.getByRole('button', { name: 'Use store credit', exact: true }).click()
  await payment.getByRole('button', { name: 'Back to payment', exact: true }).click()
  assert.equal(await dueText(), 'LKR 200.00')
  await payment.getByRole('button', { name: 'Alice Silva', exact: true }).click()
  await payment.getByRole('button', { name: 'Create new customer', exact: false }).click()
  await payment.getByPlaceholder('Full name *', { exact: true }).fill('Bob Perera')
  await payment.getByPlaceholder('Mobile *', { exact: true }).fill('0771234567')
  await payment.getByRole('button', { name: 'Create & Select', exact: true }).click()
  await payment.getByRole('button', { name: 'Bob Perera', exact: true }).waitFor()
  await page.waitForFunction(() => window.cart.wallet?.store_credit === 50)
  assert.equal(await dueText(), 'LKR 250.00', 'old customer credit must be cleared')
  assert.ok(calls.some(name => name.endsWith('create_customer')))
  const toolbar = payment.getByRole('toolbar', { name: 'Customer display quick switches' })
  await payment.getByRole('button', { name: 'Display', exact: true }).click()
  await toolbar.getByRole('button', { name: 'Bank details', exact: true }).click()
  assert.equal(await page.evaluate(() => window.displayPresentation.value.mode), 'bank')
  await payment.getByRole('button', { name: 'Display', exact: true }).click()
  await toolbar.getByRole('button', { name: 'Live sale', exact: true }).click()
  assert.equal(await page.evaluate(() => window.displayPresentation.value.mode), 'live')
  await payment.getByRole('button', { name: 'Display', exact: true }).click()
  await toolbar.getByRole('button', { name: 'Preview', exact: true }).click()
  assert.equal(await page.evaluate(() => window.displayPreviewOpen.value), true)
  await payment.getByRole('button', { name: 'Display', exact: true }).click()
  await toolbar.getByRole('button', { name: 'Customer display settings', exact: true }).click()
  await page.getByRole('dialog', { name: 'Customer display', exact: true }).waitFor()
  await page.getByRole('button', { name: 'Close display controls', exact: true }).click()
  assert.equal(await payment.evaluate(el => el.open), true)
  await page.screenshot({ path: path.join(output, 'checkout-tools-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await payment.evaluate(el => el.scrollWidth <= el.clientWidth), true)
  await page.screenshot({ path: path.join(output, 'checkout-tools-mobile.png'), fullPage: true })
  await payment.getByRole('button', { name: 'Remove customer', exact: true }).click()
  await payment.getByRole('button', { name: 'Assign or add customer', exact: true }).waitFor()
  assert.equal(await dueText(), 'LKR 300.00')
  await payment.getByRole('button', { name: 'Assign or add customer', exact: true }).click()
  await page.keyboard.press('Escape')
  assert.equal(await payment.locator('.results').count(), 0)
  assert.equal(await payment.evaluate(el => el.open), true)
  const ids = await page.locator('[id^="customer-display-icon-menu-"]').evaluateAll(elements => elements.map(el => el.id))
  assert.equal(ids.length, new Set(ids).size)
  assert.deepEqual(errors, [])
  console.log('Payment tools passed: assign/create/remove, repricing, wallet reset, native modal display switches/settings, Escape and desktop/mobile layouts.')
} finally { await browser.close(); await server.close() }
