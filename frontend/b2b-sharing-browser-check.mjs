// Real B2B Vue flows and server-rendered customer HTML. No messages or financial posts.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url)), output = path.join(root, '../docs/screenshots/b2b-sharing'), exports = path.join(root, 'node_modules/.b2b-share-artifacts')
const python = process.env.PYTHON || 'C:/Users/ESafe-Arshad/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
const fixtures = JSON.parse(execFileSync(python, ['-c', `import sys,json
sys.path.insert(0,'.');sys.path.insert(0,'frontend/node_modules/.b2b-python-tools')
from esafepos.api.test_b2b_sharing import B2BSharingTests
test=B2BSharingTests();test.setUp()
try: print(json.dumps(test.browser_fixtures()))
finally: test.doCleanups()`], { cwd: path.join(root, '..'), encoding: 'utf8' }))
await mkdir(output, { recursive: true })
await mkdir(exports, { recursive: true })
const customer = { name: 'CUST-001', customer_name: 'Weerakoon Farm Supplies', mobile_no: '0771234567' }
const invoice = { ...fixtures.invoice.document, customer_name: customer.customer_name, docstatus: 1, status: 'Unpaid', posting_date: '2026-11-28', due_date: '2026-12-28', grand_total: 253750, net_total: 253750, outstanding_amount: 203750, modified: '1', payable_total: 253750, items: fixtures.invoice.document.items.map((row, i) => ({ ...row, name: `ITEM-${i}`, warehouse: 'Stores - WA', base_rate: row.price_list_rate, discount_method: 'Amount', discount_value: row.discount_amount })) }
const receipt = { doctype: 'EsafePOS B2B Settlement', name: fixtures.receipt.document.name, company: invoice.company, customer: customer.name, customer_name: customer.customer_name, currency: 'LKR', posting_date: '2026-11-28', amount: 70000, collection_context: 'Back office', rows: [{method:'Bank Transfer',amount:50000,payment:fixtures.payment.document.name,docstatus:1,allocations:[{reference_name:invoice.name,allocated_amount:50000}]},{method:'Cheque',amount:20000,cheque:'CHQ-001',status:'Received',reference_no:'CQ-2891',reference_date:'2026-12-02',allocations:[]}] }
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp,h} from 'vue';import {createPinia} from 'pinia';import {createRouter,createMemoryHistory,RouterView} from 'vue-router';import B2BView from '/src/views/B2BView.vue';import {useSessionStore} from '/src/stores/session.js';import {setCurrency} from '/src/format.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);Object.assign(session,{company:'Weerakoon Agro',currency:'LKR',posProfile:'Cashier 2',loaded:true,user:'Administrator'});session.settings={enable_regular_invoices:1,enable_customer_balances:1};setCurrency('LKR');window.test={session};
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/b2b',component:B2BView},{path:'/customers',component:{render:()=>h('p','Customer account')}}]});await router.push('/b2b?tab=invoices');await router.isReady();window.test.router=router;
createApp({render:()=>h('div',{style:'display:flex;flex-direction:column;height:100dvh'},[h('header',{style:'background:var(--pos-blue);color:white;padding:15px 24px;font-size:14px;font-weight:700'},'ESAFE ERP POS  /  ESAFE B2B MODULE'),h(RouterView)])}).use(pinia).use(router).mount('#app');
</script></body></html>`
const server = await createServer({ root, configFile: false, cacheDir: 'node_modules/.vite-b2b-sharing-check', define: { __ESAFEPOS_VERSION__: JSON.stringify('test') }, base: '/', server: { port: 0, host: '127.0.0.1', open: false }, plugins: [vue(), { name: 'b2b-share-check', configureServer(s) {
  s.middlewares.use('/b2b-share-check.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/b2b-share-check.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1050 }, acceptDownloads: true })
page.setDefaultTimeout(15000)
const errors = [], calls = []
let denyShare = false
page.on('pageerror', error => errors.push(error.message))
await page.addInitScript(() => {
  window.shares = []; window.canShareFiles = true; window.shareOutcome = 'success'
  Object.defineProperty(navigator, 'canShare', { value: () => window.canShareFiles })
  Object.defineProperty(navigator, 'share', { value: data => {
    window.shares.push({ title: data.title, text: data.text, url: data.url, files: data.files?.map(file => ({ name: file.name, type: file.type, size: file.size })), active: navigator.userActivation.isActive })
    return window.shareOutcome === 'cancel' ? Promise.reject(new DOMException('Cancelled', 'AbortError')) : Promise.resolve()
  } })
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: async text => { window.copiedText = text } } })
  document.addEventListener('click', event => { const anchor = event.target.closest('a'); if (anchor?.href.startsWith('https://wa.me/')) { window.whatsapp = anchor.href; event.preventDefault() } })
})
await page.route('https://fonts.googleapis.com/**', route => route.abort())
await page.route('https://fonts.gstatic.com/**', route => route.abort())
await page.route('**/api/method/**', async route => {
  const method = route.request().url().split('/').pop(), args = route.request().postDataJSON(); calls.push({ method, args }); let message
  if (method.startsWith('esafepos.api.b2b_sharing.')) {
    if (denyShare) return route.fulfill({ status: 403, json: { exception: 'PermissionError: Print permission is required' } })
    const details = args.doctype === 'Sales Invoice' ? fixtures.invoice : args.doctype === 'Payment Entry' ? fixtures.payment : fixtures.receipt
    message = method.endsWith('export_pdf') ? { ...fixtures.pdf, filename: details.document.name + '.pdf', details } : details
  } else if (method.endsWith('get_context')) message = { company: invoice.company, currency: 'LKR', today: '2026-11-28', warehouse: 'Stores - WA', warehouses: ['Stores - WA'], kinds: Object.fromEntries(['Quotation', 'Sales Order', 'Delivery Note', 'Sales Invoice'].map(kind => [kind, Object.fromEntries(['read', 'create', 'write', 'submit', 'print'].map(key => [key, true]))])), can_pay: true, can_cheque: true, can_statement: true, payment_modes: [{name:'Cash',type:'Cash'}] }
  else if (method.endsWith('search_customers')) message = { items: [customer] }
  else if (method.endsWith('customer_detail')) message = { ...customer, stats: {}, wallet: {} }
  else if (method.endsWith('customer_options')) message = { addresses: [], contacts: [] }
  else if (method.endsWith('customer_account')) message = { ...fixtures.invoice.document.account, invoices: [invoice], advances: [], pending_total: 20000, advance_total: 0, can_reconcile: false }
  else if (method.endsWith('list_documents')) message = { items: args.doctype === 'Sales Invoice' ? [invoice] : [], has_more: false }
  else if (method.endsWith('get_document')) message = invoice
  else if (method.endsWith('item_units')) message = { stock_uom: 'Kg', units: [{uom:'Kg',conversion_factor:1}] }
  else if (method.endsWith('sales_progress')) message = { percent: 60, stages: [], documents: [invoice], outstanding: 203750 }
  else if (method.endsWith('list_payments')) message = { items: [{ name: fixtures.payment.document.name, docstatus: 1, posting_date: '2026-11-28', paid_amount: 50000, paid_from_account_currency: 'LKR', mode_of_payment: 'Bank Transfer', reference_no: 'TRF-250' }], settlements: [receipt], has_more: false }
  else if (method.endsWith('settlement_receipt')) message = receipt
  else throw new Error(`Unmocked API ${method}`)
  await route.fulfill({ json: { message } })
})
const dialog = () => page.getByRole('dialog')
const close = () => dialog().getByRole('button', { name: 'Close sharing', exact: true }).click()
const preview = () => page.frameLocator('.share-preview iframe')
const download = async (label, filename) => {
  const pending = page.waitForEvent('download')
  await dialog().getByRole('button', { name: label, exact: true }).click()
  const file = await pending
  assert.equal(file.suggestedFilename(), filename)
  const target = path.join(exports, filename)
  await file.saveAs(target)
  return readFile(target)
}
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/b2b-share-check.html`, { waitUntil: 'networkidle' })
  await page.locator('#b2b-customer').fill('farm'); await page.getByRole('button', { name: /Weerakoon Farm Supplies/ }).click()
  await page.getByRole('button', { name: invoice.name, exact: true }).click()
  await page.getByRole('button', { name: 'Share e-invoice', exact: true }).click()
  await preview().getByText('[Super Feed] Grower', { exact: true }).waitFor()
  console.log('Invoice sharing opened with actual customer HTML')
  assert.match(await dialog().locator('.share-balance').innerText(), /321,750/)
  assert.match(await dialog().locator('.share-invoice-owed').innerText(), /203,750/)
  assert.match(await preview().locator('.account').innerText(), /321,750/)
  assert.match(await preview().locator('.item-table').innerText(), /Discount \/ unit/)
  await page.screenshot({ path: path.join(output, 'invoice-desktop.png'), fullPage: true })
  await dialog().getByRole('link', { name: 'WhatsApp', exact: true }).click()
  assert.match(await page.evaluate(() => window.whatsapp), /^https:\/\/wa.me\/94771234567\?text=/)
  assert.match(decodeURIComponent(await page.evaluate(() => window.whatsapp)), /Customer outstanding: LKR 321,750.00/)
  await dialog().getByLabel('Customer WhatsApp number').fill('')
  assert.match(await dialog().getByRole('link', { name: 'WhatsApp', exact: true }).getAttribute('href'), /^https:\/\/wa.me\/\?text=/)
  await dialog().getByLabel('Customer WhatsApp number').fill('bad number')
  assert.equal(await dialog().locator('a[aria-disabled="true"]').count(), 1)
  await dialog().getByLabel('Customer WhatsApp number').fill('0771234567')
  await dialog().getByRole('button', { name: 'Copy link', exact: true }).click()
  assert.match(await page.evaluate(() => window.copiedText), /\/b2b-invoice\?/)
  await dialog().getByRole('button', { name: 'Share link…', exact: true }).click()
  assert.equal(await page.evaluate(() => window.shares.at(-1).active), true)
  assert.match(await page.evaluate(() => window.shares.at(-1).url), /\/b2b-invoice\?/)
  const pdf = await download('Get PDF', invoice.name + '.pdf')
  assert.equal(pdf.subarray(0, 5).toString(), '%PDF-')
  await dialog().getByRole('button', { name: 'Share PDF…', exact: true }).click()
  assert.equal(await page.evaluate(() => window.shares.at(-1).files[0].type), 'application/pdf')
  assert.equal(await page.evaluate(() => window.shares.at(-1).active), true, 'PDF native sharing is inside the click activation')
  await page.evaluate(() => window.shareOutcome = 'cancel')
  await dialog().getByRole('button', { name: 'Share PDF…', exact: true }).click()
  assert.equal(await dialog().getByRole('alert').count(), 0, 'share sheet cancellation is not a failure or send confirmation')
  await page.evaluate(() => window.shareOutcome = 'success')
  const png = await download('Get image', invoice.name + '.png')
  assert.equal(png.subarray(1, 4).toString(), 'PNG')
  assert.ok(png.length > 10000, 'customer document actually rasterized')
  await dialog().getByRole('button', { name: 'Share image…', exact: true }).click()
  assert.equal(await page.evaluate(() => window.shares.at(-1).files[0].type), 'image/png')
  assert.equal(await page.evaluate(() => window.shares.at(-1).active), true, 'PNG native sharing is inside the click activation')
  for (const [width, height] of [[768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height }); await dialog().locator('.share-layout').evaluate(node => node.scrollTop = 0)
    await page.screenshot({ path: path.join(output, `invoice-${width}.png`), fullPage: true })
    assert.equal(await dialog().evaluate(node => node.scrollWidth <= node.clientWidth), true, `dialog fits ${width}px`)
    assert.equal(await preview().locator('body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `customer document fits ${width}px`)
  }
  await page.keyboard.press('Escape'); await dialog().waitFor({state:'detached'})
  assert.equal(await page.evaluate(() => document.activeElement.textContent.includes('Share e-invoice')), true, 'focus returns to opener')
  await page.setViewportSize({ width: 1440, height: 1050 })
  const quick = page.waitForEvent('download'); await page.getByRole('button', { name: 'Get PDF', exact: true }).click()
  assert.equal((await quick).suggestedFilename(), invoice.name + '.pdf'); await close()
  await page.getByRole('tab', { name: 'Payments', exact: true }).first().click()
  await page.getByRole('button', { name: 'Share receipt', exact: true }).click()
  await preview().getByText('TRF-250 2026-11-28', { exact: true }).waitFor()
  assert.match(await preview().locator('.b2b-share-document').innerText(), /Posted payments/)
  await close()
  await page.getByRole('button', { name: `Receipt ${receipt.name}`, exact: true }).click()
  await page.locator('.b2b-receipt-section').getByRole('button', { name: 'Share receipt', exact: true }).click()
  await preview().getByText('Awaiting clearance', { exact: false }).first().waitFor()
  assert.match(await preview().locator('.b2b-share-document').innerText(), /LKR 50,000.00/)
  assert.match(await preview().locator('.b2b-share-document').innerText(), /CQ-2891/)
  await page.screenshot({ path: path.join(output, 'receipt-desktop.png'), fullPage: true })
  await page.evaluate(() => window.canShareFiles = false)
  await download('Get PDF', receipt.name + '.pdf')
  assert.equal(await dialog().getByRole('button', { name: 'Share PDF…', exact: true }).count(), 0)
  await dialog().getByText('This browser does not support sharing this file directly.', { exact: false }).waitFor()
  await download('Get image', receipt.name + '.png')
  assert.equal(await dialog().getByRole('button', { name: 'Share image…', exact: true }).count(), 0)
  await close()
  denyShare = true
  await page.locator('.b2b-receipt-section').getByRole('button', { name: 'Share receipt', exact: true }).click()
  await dialog().getByRole('alert').filter({hasText:'Print permission is required'}).waitFor()
  assert.equal(await dialog().locator('iframe').count(), 0)
  denyShare = false; await dialog().getByRole('button', { name: 'Retry', exact: true }).click()
  await preview().getByText('Awaiting clearance', { exact: false }).first().waitFor()
  await page.evaluate(() => window.test.session.posProfile = 'Different outlet')
  await dialog().waitFor({state:'detached'})
  assert.equal(await page.locator('.share-preview iframe').count(), 0, 'outlet change removes prior customer files and preview')
  await page.evaluate(() => window.test.session.posProfile = 'Cashier 2')
  await page.locator('#b2b-customer').fill('farm'); await page.getByRole('button', { name: /Weerakoon Farm Supplies/ }).click()
  await page.getByRole('button', { name: 'Share receipt', exact: true }).click()
  await preview().getByText('TRF-250 2026-11-28', { exact: true }).waitFor()
  await page.evaluate(() => window.test.session.posProfile = 'Different outlet')
  await dialog().waitFor({state:'detached'})
  assert.equal(await page.locator('.share-preview iframe').count(), 0, 'native payment sharing also closes on outlet change')
  assert.equal(errors.length, 0, errors.join('\n'))
  assert.equal(calls.some(row => /receive_settlement|submit_document|send_message/.test(row.method)), false, 'sharing never posts or sends')
  console.log('B2B sharing browser checks passed: invoice and native/grouped receipt controls, actual customer template and PNG files, PDF downloads, WhatsApp recipient/contact picker, active-click native file sharing, cancellation/unsupported-browser fallbacks, permission/outlet guards, keyboard focus and desktop/tablet/mobile layouts. PDF engine and OS share targets are fixture boundaries.')
} catch (error) { console.error(error); console.error(await page.locator('body').innerText().catch(() => 'Browser closed')); throw error }
finally { if (errors.length) console.error(errors); await browser.close(); await Promise.race([server.close(), new Promise(resolve => setTimeout(resolve, 3000))]) }
