// Actual App + Sell view and durable stores; fixture API, no live sales.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const item = { item_code: 'RICE', item_name: 'Rice 1 kg', price: 250, actual_qty: 100, is_stock_item: 1, stock_uom: 'Bag' }
const boot = { user: 'Administrator', user_fullname: 'Cashier', pos_profile: 'Till A', available_profiles: ['Till A', 'Till B'], company: 'Esafe Grocery', currency: 'LKR', price_list: 'Standard Selling', default_customer: 'Walk-in', default_customer_name: 'Walk-in', register_session: { name: 'SHIFT-A', opened_by: 'Administrator' }, payment_modes: [{ mode_of_payment: 'Cash', type: 'Cash', default: 1 }], permissions: { sell: true, customers: true, is_manager: true }, settings: { shift_scope: 'Per outlet', enable_price_checker: 1, background_upload: 0, esafe_printing: { automatic_receipt: false } } }
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp} from 'vue';import{createPinia}from'pinia';import{createRouter,createMemoryHistory}from'vue-router';import App from '/src/App.vue';import SellView from '/src/views/SellView.vue';import{useSessionStore}from'/src/stores/session.js';import{useCatalogStore}from'/src/stores/catalog.js';import{useCartStore}from'/src/stores/cart.js';import{useHelpStore}from'/src/stores/help.js';import{printManager}from'/src/printing/index.js';import*as offline from'/src/offline.js';import'/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),catalog=useCatalogStore(pinia),cart=useCartStore(pinia);session._applyBootstrap(${JSON.stringify(boot)});session.loaded=true;session.bootstrap=async()=>{};useHelpStore(pinia).init=()=>{};printManager.resume=async()=>{};
await offline.kvSet('bootstrap',${JSON.stringify(boot)});await offline.saveCatalog([${JSON.stringify(item)}],{user:session.user,pos_profile:session.posProfile,saved_at:new Date().toISOString()});
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:SellView},{path:'/register',component:{template:'<p>Register</p>'}}]});await router.push('/');await router.isReady();createApp(App).use(pinia).use(router).mount('#app');window.test={session,catalog,cart,offline};window.ready=true;
</script></body></html>`
const server = await createServer({ base: '/', server: { host: '127.0.0.1', port: 0 }, plugins: [{ name: 'offline-sales-test', configureServer(s) { s.middlewares.use('/offline-sales.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/offline-sales.html', html)) }) } }] })
await server.listen()
const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
try {
  const page = await browser.newPage({ viewport: { width: 1024, height: 768 } }), errors = []
  page.on('pageerror', e => { errors.push(e.message); console.error(e.message) })
  await page.route('https://fonts.googleapis.com/**', r => r.abort())
  await page.route('**/api/method/**', r => {
    const url = r.request().url()
    const message = url.endsWith('.ping') ? { ok: true, user: boot.user } : url.endsWith('.get_full_catalog') ? [item] : url.endsWith('.get_items') || url.endsWith('.item_updates') ? { items: [item] } : url.endsWith('.recent_customers') ? { customers: [] } : {}
    return r.fulfill({ json: { message } })
  })
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/offline-sales.html`, { waitUntil: 'domcontentloaded' })
  await page.waitForFunction(() => window.ready && window.test.catalog.items.length === 1)
  const out = '../docs/screenshots/offline-workspace'
  await mkdir(out, { recursive: true })
  for (const [width, height] of [[1440,900],[1024,768],[800,600],[390,844]]) {
    await page.setViewportSize({ width, height })
    const box = await page.locator('.topbar').boundingBox()
    assert.ok(box.height <= 56, `${width}: one-row header`)
    assert.ok(await page.locator('.topbar').evaluate(el => el.scrollWidth <= el.clientWidth), `${width}: header fits`)
    assert.equal(await page.locator('.pos-tools > summary .icon').isVisible(), true, 'Tools icon stays visible')
    await page.screenshot({ path: `${out}/header-${width}.png` })
  }
  await page.setViewportSize({ width: 800, height: 600 })
  await page.locator('.pos-tools > summary').click()
  await page.getByRole('button', { name: 'Sales keyboard shortcuts', exact: true }).waitFor()
  await page.screenshot({ path: `${out}/tools-menu.png` })
  await page.getByRole('button', { name: 'Sales keyboard shortcuts', exact: true }).click()
  await page.getByRole('dialog', { name: 'Sales keyboard shortcuts' }).waitFor()
  assert.equal(await page.locator('.pos-tools').getAttribute('open'), null, 'Tools closes when a dialog opens')
  await page.keyboard.press('Escape')
  await page.getByText('Connection', { exact: true }).click()
  await page.getByRole('region', { name: 'Connection, cache & sync' }).getByRole('button', { name: 'Recheck connection', exact: true }).waitFor()
  await page.getByRole('button', { name: 'Send & sync', exact: true }).waitFor()
  await page.screenshot({ path: `${out}/connection-menu.png` })
  await page.locator('.cache-status > summary').click()
  await page.getByRole('button', { name: 'Recheck cache', exact: true }).waitFor()
  await page.keyboard.press('Escape')
  assert.equal(await page.locator('.connection-menu').getAttribute('open'), null)
  await page.keyboard.press('F2')
  assert.equal(await page.locator('.search-box input').evaluate(el => el === document.activeElement), true)
  await page.keyboard.press('F9')
  await page.getByRole('dialog', { name: 'Sales keyboard shortcuts' }).waitFor()
  await page.screenshot({ path: `${out}/keyboard.png` })
  await page.keyboard.press('F4')
  assert.equal(await page.locator('.pay-overlay[open]').count(), 0, 'No checkout behind help')
  await page.keyboard.press('Escape')
  await page.context().setOffline(true)
  await page.waitForFunction(() => window.test.session.offline)
  for (const [key, title] of [['F3', 'Select customer'], ['F7', 'Parked sales'], ['F8', 'Price & stock check']]) {
    await page.keyboard.press(key)
    await page.getByText(title, { exact: true }).waitFor()
    if (key === 'F8') {
      await page.locator('.pc-search input').fill('RICE')
      await page.locator('.pc-search input').press('Enter')
      await page.locator('.pc-list').getByText('Rice 1 kg', { exact: true }).waitFor()
    }
    await page.keyboard.press('F4')
    assert.equal(await page.locator('.pay-overlay[open]').count(), 0)
    await page.keyboard.press('Escape')
    await page.locator('.modal-backdrop').waitFor({ state: 'detached' })
  }
  await page.evaluate(() => window.test.catalog.fetch())
  assert.equal(await page.evaluate(() => window.test.catalog.items[0].item_code), 'RICE')
  await page.evaluate(() => window.test.cart.addItem(window.test.catalog.items[0]))
  await page.keyboard.press('F6')
  await page.getByText('Park this sale', { exact: true }).waitFor()
  await page.getByRole('button', { name: 'Park Sale', exact: true }).click()
  await page.waitForFunction(() => window.test.cart.lines.length === 0)
  assert.equal(await page.evaluate(() => window.test.cart.lines.length), 0)
  assert.equal(await page.evaluate(() => window.test.offline.listLocalParked('Administrator', 'Till B').then(rows => rows.length)), 0, 'Drafts stay scoped to their outlet')
  await page.keyboard.press('F7')
  await page.getByText('Saved on this device', { exact: false }).waitFor()
  await page.getByRole('button', { name: 'Retrieve', exact: true }).click()
  await page.waitForFunction(() => window.test.cart.lines.length === 1)
  assert.equal(await page.evaluate(() => window.test.cart.lines.length), 1)
  await page.keyboard.press('F4')
  await page.locator('.pay-overlay[open]').waitFor()
  await page.locator('.pay-overlay input[type="number"]').first().press('Enter')
  await page.keyboard.press('F10')
  await page.getByText('Sale queued (offline)', { exact: true }).first().waitFor()
  assert.equal(await page.evaluate(() => window.test.offline.queueCount()), 1)
  await page.screenshot({ path: `${out}/offline-sale.png` })
  await page.keyboard.press('F10')
  await page.getByRole('dialog', { name: 'Thank you very much for your purchase!' }).waitFor()
  await page.keyboard.press('F10')
  await page.locator('.sale-thank-you').waitFor({ state: 'detached' })
  await page.evaluate(() => { window.test.cart.addItem(window.test.catalog.items[0]); window.test.session.locked = true })
  await page.keyboard.press('F4')
  assert.equal(await page.locator('.pay-overlay[open]').count(), 0)
  await page.evaluate(() => { window.test.session.locked = false; window.test.session.stopHeartbeat() })
  assert.deepEqual(errors, [])
  console.log('PASS compact real App at 1440/1024/800/390, connection menu, keyboard guards, offline cash checkout and next sale')
} catch (error) { console.error(error); process.exitCode = 1 }
finally { await browser.close(); await server.close() }
