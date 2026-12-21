// Browser regression checks for receipt geometry. Requires Playwright and Chrome.
// Run: node receipt-check.mjs
// Optional: PLAYWRIGHT_MODULE (module URL), CHROME_PATH, RECEIPT_ARTIFACTS (output folder).
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright')
const root = path.dirname(fileURLToPath(import.meta.url))
const output = process.env.RECEIPT_ARTIFACTS
if (output) await mkdir(output, { recursive: true })
const server = await createServer({
  root, base: '/', server: { port: 0, host: '127.0.0.1', open: false, hmr: false },
  plugins: [{
    name: 'receipt-check',
    configureServer(server) {
      server.middlewares.use('/receipt-check.html', async (req, res) => {
        res.setHeader('Content-Type', 'text/html')
        res.end(await server.transformIndexHtml('/receipt-check.html', html))
      })
    },
  }],
})
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>
<div id="app"></div><script type="module">
import { createApp, h, nextTick, reactive } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import ReceiptModal from '/src/components/ReceiptModal.vue'
import CustomersView from '/src/views/CustomersView.vue'
import HistoryView from '/src/views/HistoryView.vue'
import { createReceiptPrintFrame } from '/src/receiptPrint.js'
import { useSessionStore } from '/src/stores/session.js'
import { cashDrawer, printManager } from '/src/printing/index.js'
import { setAutomaticReceipt } from '/src/printing/autoReceipt.js'
import { processingOperations } from '/src/processing.js'
import '/src/styles.css'
const receipt = reactive({ name: 'ACC-PSINV-2026-00004', company: 'Weerakoon Agro',
  posting_date: '2026-11-07', posting_time: '04:28:56', customer_name: 'Walk-in customer',
  cashier: 'Cashier', terminal: 'Sales-01', currency: 'LKR', grand_total: 2000,
  items: [{ item_name: 'Test', qty: 2, rate: 1000, price_list_rate: 1000, amount: 2000 }],
  payments: [{ mode_of_payment: 'Cash', amount: 2000 }], receipt_settings: {} })
const pinia = createPinia()
const view = new URLSearchParams(location.search).get('view')
const session = useSessionStore(pinia)
session.user = 'fixture'
window.notices = []
session.notify = message => window.notices.push(message)
session.settings = { receipt_template: 'Retail', receipt_show_payments: 1, receipt_show_unit_price: 1 }
const offlineAuto = new URLSearchParams(location.search).get('offlineAuto')
const slowPrint = new URLSearchParams(location.search).get('slowPrint')
const visible = reactive({ receipt: true })
if (offlineAuto || slowPrint) {
  setAutomaticReceipt(session.posProfile,true)
  session.settings.esafe_printing = { silent: true, automatic_receipt: true, receipt_output: 'raw' }
  if (offlineAuto || slowPrint === 'browser') session.settings.esafe_printing.silent = false
  session.printFormat = 'Server-only format'
  receipt.offline = offlineAuto === 'receipt'
  window.printCalls = 0
  const append = Node.prototype.appendChild
  Node.prototype.appendChild = function (child) {
    const result = append.call(this, child)
    if (child instanceof HTMLIFrameElement) child.contentWindow.print = () => { window.printCalls++ }
    return result
  }
  if (offlineAuto === 'navigator') Object.defineProperty(navigator, 'onLine', { get: () => false })
}
if (slowPrint) {
  if (slowPrint === 'render') {
    const binding = printManager.binding
    printManager.binding = async (...args) => {
      if (processingOperations.some(operation => operation.label === 'Preparing receipt…')) await new Promise(resolve => { window.releaseRender = resolve })
      return binding(...args)
    }
  }
  if (slowPrint === 'browser') receipt.receipt_settings.receipt_logo = '/slow-logo.svg'
  cashDrawer.beforeReceipt = async () => {
    if (slowPrint === 'drawer-failed') {
      window.printStage = 'drawer-failed'
      const {OfflineError}=await import('/src/api.js')
      throw new OfflineError()
    }
    if (slowPrint === 'drawer') {
      window.printStage = 'drawer'
      await new Promise(resolve => { window.releasePrint = resolve })
    }
  }
  printManager.dispatch = async () => {
    window.printStage = 'dispatch'
    if (slowPrint === 'native') await new Promise(resolve => { window.releasePrint = resolve })
    window.printStage = 'settled'
    return { state: 'unknown' }
  }
}
session.offline = !view
if (offlineAuto) session.offline = offlineAuto === 'session'
if (slowPrint) session.offline = slowPrint === 'browser'
session.company = 'Weerakoon Agro'
session.posProfile = 'Sales-01'
const router = createRouter({ history: createMemoryHistory(),
  routes: [{ path: '/', component: CustomersView }, { path: '/history', component: HistoryView }] })
createApp({ render: () => view === 'customers' ? h(CustomersView) : view === 'history' ? h(HistoryView)
  : !visible.receipt ? h('div', { id: 'next-sale' }, 'Ready for next sale')
  : h(ReceiptModal, { receipt, autoPrint: !!offlineAuto || !!slowPrint, checkoutCompletion: !!slowPrint,
    onClose: () => { visible.receipt = false }, onUpdated: (updated) => Object.assign(receipt, updated) }) }).use(pinia).use(router).mount('#app')
window.enableWalkIn = () => {
  session.offline = false
  receipt.walk_in_code = 'W-0123456789ABCDEF'
  receipt.customer_name = receipt.walk_in_code
  receipt.can_edit_customer_details = true
}
window.prepare = async ({ width, count, template = 'Retail', currency = 'LKR', dark = false, rtl = false, extras = false, customFooter = '' }) => {
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  document.documentElement.dir = rtl ? 'rtl' : 'ltr'
  receipt.currency = currency
  receipt.receipt_settings = { receipt_paper_width: width + 'mm', receipt_template: template,
    receipt_show_item_code: extras, receipt_show_serial: extras,
    receipt_logo: extras ? '/receipt-logo.svg' : '', receipt_footer: customFooter }
  receipt.items = Array.from({ length: count }, (_, i) => ({
    item_name: count === 1 ? 'Test' : 'Ceylon Salt Iodated Table Salt 400 G',
    qty: i ? 1.01 : 2, rate: 1000, price_list_rate: 1200, amount: i ? 1010 : 2000,
    item_code: 'LONG-ITEM-CODE-1234567890', serial_no: 'SN-1234567890'
  }))
  receipt.grand_total = receipt.items.reduce((sum, item) => sum + item.amount, 0)
  receipt.payments[0].amount = receipt.grand_total
  await nextTick()
  await createReceiptPrintFrame(document.getElementById('receipt-print'), { paperWidth: width, printableWidth: width })
}
window.ready = true
</script></body></html>`
await server.listen()
const browser = await chromium.launch({ headless: true, ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: 'chrome' }) })
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  await page.route('https://fonts.googleapis.com/**', (route) => route.abort())
  await page.route('**/receipt-logo.svg', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 150))
    await route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="200" height="100" fill="black"/></svg>' })
  })
  const errors = []
  page.on('pageerror', (error) => { errors.push(error.message); console.error(error.message) })
  for (const mode of ['drawer', 'drawer-failed', 'native', 'render', 'network', 'unknown', 'browser']) {
    const slowPage = await browser.newPage({ viewport: mode === 'drawer' ? { width: 390, height: 844 } : { width: 1440, height: 1000 } })
    await slowPage.route('https://fonts.googleapis.com/**', route => route.abort())
    let logoReleased = false
    const logos = []
    await slowPage.route('**/slow-logo.svg', async route => {
      if (!logoReleased) await new Promise(resolve => logos.push(resolve))
      await route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><rect width="20" height="20"/></svg>' })
    })
    await slowPage.route('**/api/method/**', async route => {
      if (mode === 'network') return route.abort()
      await route.fulfill({ json: { message: { data: 'AA==' } } })
    })
    await slowPage.goto(`http://127.0.0.1:${server.httpServer.address().port}/receipt-check.html?slowPrint=${mode}`, { waitUntil: 'domcontentloaded' })
    await slowPage.waitForFunction(() => window.ready)
    if (mode === 'browser') await slowPage.locator('#receipt-print-frame').waitFor({ state: 'attached' })
    else if (mode === 'render') await slowPage.waitForFunction(() => typeof window.releaseRender === 'function')
    else if (mode === 'network') await slowPage.waitForFunction(() => window.printStage === 'settled')
    else await slowPage.waitForFunction(stage => window.printStage === stage, mode === 'drawer-failed' ? 'drawer-failed' : mode === 'drawer' ? 'drawer' : mode === 'native' ? 'dispatch' : 'settled')
    if (mode === 'drawer-failed') {
      await slowPage.waitForFunction(async()=>!(await import('/src/processing.js')).processingOperations.length)
      assert.equal(await slowPage.evaluate(()=>window.printCalls),0,'Drawer network failure must not trigger automatic browser fallback')
      assert.equal(await slowPage.evaluate(()=>window.printStage),'drawer-failed','Automatic native dispatch remains paused')
      slowPage.once('dialog',dialog=>dialog.accept())
      await slowPage.getByRole('button',{name:'Print receipt',exact:true}).click()
      await slowPage.waitForFunction(()=>window.printStage==='settled')
    }
    const finish = slowPage.getByRole('button', { name: 'Thank customer', exact: true })
    assert.equal(await finish.isEnabled(), true, `${mode}: finishing must never wait for printing`)
    if (mode === 'drawer' || mode === 'native') {
      const screenshots = path.resolve(root, '../docs/screenshots/offline-printing')
      await mkdir(screenshots, { recursive: true })
      await finish.scrollIntoViewIfNeeded()
      await slowPage.screenshot({ path: path.join(screenshots, mode === 'drawer' ? 'continue-mobile.png' : 'continue-desktop.png'), fullPage: true })
    }
    await finish.click()
    await slowPage.getByRole('button', { name: 'New Sale', exact: true }).click()
    await slowPage.locator('#next-sale').waitFor()
    if (mode === 'render') await slowPage.evaluate(() => window.releaseRender())
    if (mode === 'browser') { logoReleased = true; logos.forEach(resolve => resolve()) }
    if (mode === 'drawer' || mode === 'native') await slowPage.evaluate(() => window.releasePrint())
    if (mode === 'native') await slowPage.waitForFunction(() => window.printStage === 'settled')
    await slowPage.waitForFunction(async () => {
      const { processingOperations } = await import('/src/processing.js')
      return processingOperations.length === 0
    })
    if (mode === 'render') await slowPage.waitForFunction(() => window.printStage === 'settled' || window.notices.length > 0)
    assert.equal(await slowPage.evaluate(() => window.printCalls), 0, 'No delayed browser dialog or uncertain-job duplicate; native receipts do not depend on ERP')
    if (mode === 'drawer' || mode === 'render') assert.equal(await slowPage.evaluate(() => window.printStage === 'settled'), true, 'An automatic native receipt already being prepared continues for its completed sale: '+JSON.stringify(await slowPage.evaluate(()=>window.notices)))
    console.log(`PASS ${mode}: next sale remains available and delayed output is guarded`)
    await slowPage.close()
  }
  for (const mode of ['session', 'receipt', 'navigator']) {
    const requests = []
    const offlinePage = await browser.newPage()
    await offlinePage.route('https://fonts.googleapis.com/**', route => route.abort())
    await offlinePage.route('**/api/method/**', route => { requests.push(route.request().url()); return route.abort() })
    await offlinePage.goto(`http://127.0.0.1:${server.httpServer.address().port}/receipt-check.html?offlineAuto=${mode}`)
    await offlinePage.waitForFunction(() => window.printCalls === 1)
    assert.equal(await offlinePage.locator('#receipt-print-frame').count(), 1, `${mode}: prepare a local receipt`)
    assert.deepEqual(requests, [], `${mode}: offline printing must not request server output or authorization`)
    console.log(`PASS ${mode}: offline receipt uses browser printing when silent printing is disabled`)
    await offlinePage.close()
  }
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/receipt-check.html`, { waitUntil: 'domcontentloaded', timeout:60000 })
  await page.waitForFunction(() => window.ready)
  let shortHeight = 0
  for (const config of [
    { width: 80, count: 1 },
    { width: 80, count: 13, dark: true },
    { width: 58, count: 13 },
    { width: 80, count: 80 },
    { width: 58, count: 1, template: 'Classic', rtl: true },
    { width: 80, count: 1, template: 'Compact' },
    { width: 80, count: 5, template: 'Table', customFooter: 'Visit again!\nESAFE ERP+POS - pos.esafe.lk' },
    { width: 58, count: 13, template: 'Table', dark: true, extras: true },
    { width: 80, count: 1, template: 'Standard' },
    { width: 58, count: 1, template: 'Detailed' },
    { width: 80, count: 1, currency: 'KWD' },
    { width: 58, count: 1, currency: 'JPY' },
    { width: 58, count: 13, extras: true },
  ]) {
    await page.evaluate((config) => window.prepare(config), config)
    assert.equal(await page.locator('#receipt-print-frame').count(), 1, 'Repeated printing must remove stale frames')
    const frame = page.frames().find((frame) => frame !== page.mainFrame())
    const geometry = await frame.evaluate(() => {
      const receipt = document.getElementById('receipt-print')
      const rect = receipt.getBoundingClientRect()
      const cells = [...receipt.querySelectorAll('.retail-item-values td, .retail-no')]
      const grid = receipt.querySelector('.retail-items th')
      return { width: rect.width, height: rect.height, scrollWidth: receipt.scrollWidth,
        color: getComputedStyle(receipt).color,
        fontSize: getComputedStyle(receipt).fontSize,
        overflow: cells.filter((cell) => cell.scrollWidth > cell.clientWidth + 1).length,
        amounts: cells.map((cell) => cell.textContent),
        counts: receipt.querySelector('.retail-counts')?.textContent,
        footer: receipt.querySelector('footer').innerText,
        barcode: receipt.querySelector('.receipt-barcode')?.textContent.trim(),
        barcodeWidth: receipt.querySelector('.receipt-barcode svg')?.getBoundingClientRect().width,
        grid: grid && [getComputedStyle(grid).borderInlineEndStyle, getComputedStyle(grid).borderInlineEndColor],
        logoHeight: receipt.querySelector('img')?.getBoundingClientRect().height,
        mode: document.compatMode,
        html: '<!doctype html>' + document.documentElement.outerHTML }
    })
    assert.ok(Math.abs(geometry.width - config.width * 96 / 25.4) < 1, 'Paper width must match saved settings')
    assert.ok(geometry.scrollWidth <= geometry.width + 1, 'Receipt must fit the roll')
    assert.equal(geometry.overflow, 0, 'Price columns must fit without clipping')
    assert.equal(geometry.mode, 'CSS1Compat', 'Table fonts must inherit in standards mode')
    assert.equal(geometry.barcode, 'ACC-PSINV-2026-00004')
    assert.ok(geometry.barcodeWidth > 0 && geometry.barcodeWidth < geometry.width)
    assert.equal(geometry.footer.split('\n').filter((line) => line === 'ESAFE ERP+POS - pos.esafe.lk | +94 7777 567 52').length, 1)
    if (config.customFooter) assert.match(geometry.footer, /Visit again!/)
    if (config.template === 'Table') assert.deepEqual(geometry.grid, ['solid', 'rgb(0, 0, 0)'])
    assert.ok(!geometry.counts?.includes('999999'), 'Fractional quantity sums must not print floating-point noise')
    if (config.extras) assert.ok(geometry.logoHeight > 0, 'Wait for logo loading before measuring paper')
    assert.equal(geometry.color, 'rgb(0, 0, 0)', 'Dark-mode receipts must print black')
    assert.ok(parseFloat(geometry.fontSize) >= 11, 'Thermal text must remain readable')
    if (config.count === 1 && config.width === 80 && !config.template && !config.currency) shortHeight = geometry.height
    if (config.count > 1) assert.ok(geometry.height > shortHeight, 'Paper must grow with the receipt')
    if (config.currency === 'KWD') assert.ok(geometry.amounts.some((amount) => amount.includes('2,000.000')))
    if (config.currency === 'JPY') assert.ok(geometry.amounts.some((amount) => amount.includes('2,000') && !amount.includes('.')))

    // Render the exact prepared document as a PDF: screen and print geometry
    // must agree or auto-sized thermal paper will clip/produce blank pages.
    const printPage = await browser.newPage()
    await printPage.route('**/receipt-logo.svg', (route) => route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="200" height="100" fill="black"/></svg>' }))
    await printPage.setContent(geometry.html)
    await printPage.emulateMedia({ media: 'print' })
    const printedHeight = await printPage.locator('#receipt-print').evaluate((el) => el.getBoundingClientRect().height)
    assert.ok(Math.abs(printedHeight - geometry.height) < 1, 'Measurement must use the final print layout')
    const pdf = await printPage.pdf({ preferCSSPageSize: true, displayHeaderFooter: true })
    const pdfText = pdf.toString('latin1')
    assert.match(pdfText, /\/Type \/Pages\s*\/Count 1\b/, 'Each receipt must occupy one fitted page')
    const box = pdfText.match(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/)
    assert.ok(box, 'PDF must declare its page dimensions')
    assert.ok(Math.abs(Number(box[1]) - config.width * 72 / 25.4) < 1)
    assert.ok(Number(box[2]) * 96 / 72 >= geometry.height - 1)
    assert.ok(Number(box[2]) * 96 / 72 < geometry.height + 10, 'No long blank paper tail')
    if (output && config.width === 80 && config.count === 13) {
      await printPage.setViewportSize({ width: Math.ceil(geometry.width), height: Math.ceil(geometry.height) })
      await printPage.screenshot({ path: path.join(output, 'receipt-80mm.png'), fullPage: true })
    }
    if (output && config.template === 'Table') {
      await printPage.setViewportSize({ width: Math.ceil(geometry.width), height: Math.ceil(geometry.height) })
      await printPage.screenshot({ path: path.join(output, `receipt-table-${config.width}mm.png`), fullPage: true })
    }
    await printPage.close()
    console.log('PASS', JSON.stringify(config), `${Math.round(geometry.height * 25.4 / 96)}mm content`)
  }
  await page.evaluate(() => window.prepare({ width: 80, count: 13 }))
  if (output) {
    await page.screenshot({ path: path.join(output, 'receipt-desktop.png') })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({ path: path.join(output, 'receipt-mobile.png') })
  }
  // Exercise the real Print receipt button without opening a native dialog.
  await page.evaluate(() => {
    window.printCalls = 0
    const append = document.body.appendChild
    document.body.appendChild = function (node) {
      const result = append.call(this, node)
      if (node.id === 'receipt-print-frame') {
        node.contentWindow.print = () => {
          window.printCalls++
          node.contentWindow.dispatchEvent(new Event('afterprint'))
        }
      }
      return result
    }
  })
  for (let count = 1; count <= 2; count++) {
    await page.getByRole('button', { name: 'Print receipt', exact: true }).click()
    await page.waitForFunction((count) => window.printCalls === count && !document.getElementById('receipt-print-frame'), count)
  }
  assert.equal(await page.locator('#receipt-print').count(), 1, 'Printing must leave the original receipt intact')
  console.log('PASS print button, offline reprint and afterprint cleanup')
  await page.evaluate(() => window.enableWalkIn())
  await page.locator('#receipt-print').getByText('W-0123456789ABCDEF').waitFor()
  await page.route('**/api/method/esafepos.api.sales.save_walk_in_details', async (route) => {
    const { invoice, mobile_no, customer_name } = route.request().postDataJSON()
    assert.equal(invoice, 'ACC-PSINV-2026-00004')
    assert.equal(mobile_no, '0770000000')
    assert.equal(customer_name, undefined)
    await route.fulfill({ json: { message: {
      walk_in_code: 'W-0123456789ABCDEF',
      customer_name: '0770000000',
      receipt_contact: '0770000000',
      customer_phone: '0770000000',
    } } })
  })
  await page.getByRole('tab', { name: 'Customer',exact:true }).click(); await page.getByRole('button', { name: 'Change customer name' }).click()
  assert.equal(await page.getByLabel('Customer name', { exact: true }).count(), 0)
  await page.getByLabel('Contact number').fill('0770000000')
  await page.getByRole('button', { name: 'Save details' }).click()
  await page.locator('#receipt-print').getByText('0770000000', { exact: true }).waitFor()
  await page.locator('#receipt-print').getByText('W-0123456789ABCDEF').waitFor()
  console.log('PASS receipt code and phone-only editor after sale')
  await page.unroute('**/api/method/esafepos.api.sales.save_walk_in_details')
  const customer = { name: 'ESAFE POS Walk-in', customer_name: 'ESAFE POS Walk-in', customer_type: 'Individual' }
  const sample = { name: 'POS-001', company: 'Weerakoon Agro', currency: 'LKR', posting_date: '2026-11-16',
    posting_time: '10:00:00', docstatus: 1, grand_total: 425, customer_name: customer.customer_name,
    items: [], can_edit_customer_details: true, receipt_contact: '' }
  const member = { name: 'CUSTOMER-1', customer_name: 'Existing member', mobile_no: '0770000001' }
  let matchingMember = true
  await page.route('**/api/method/**', async (route) => {
    const method = route.request().url().split('.').pop()
    const payload = route.request().postDataJSON() || {}
    let message = []
    if (method === 'search_customers') {
      message = payload.for_receipt ? matchingMember ? [member] : [] : { items: [customer], has_more: false }
    }
    if (method === 'customer_detail') message = { ...customer, stats: {}, wallet: {} }
    if (method === 'search_sales') {
      message = !payload.filters?.search || [sample.name, sample.receipt_contact].includes(payload.filters.search) ? [sample] : []
    }
    if (method === 'get_receipt') message = sample
    if (method === 'save_walk_in_details') {
      assert.equal(payload.invoice, sample.name)
      const number = payload.mobile_no
      const name = payload.customer_name || ''
      assert.equal(payload.customer_name, sample.receipt_contact ? 'Nimal' : undefined)
      Object.assign(sample, { customer_name: name || number, customer_phone: number, receipt_contact: number, receipt_name: name })
      message = sample
    }
    if (method === 'link_receipt_customer') {
      assert.equal(payload.invoice, sample.name)
      if (matchingMember) assert.equal(payload.customer, member.name)
      else {
        assert.equal(payload.new_customer.mobile_no, '0770000001')
        assert.equal(payload.new_customer.customer_name, '')
      }
      Object.assign(sample, { can_link_customer: false, linked_customer: member.name,
        customer_name: matchingMember ? member.customer_name : sample.receipt_contact })
      message = sample
    }
    await route.fulfill({ json: { message } })
  })
  for (const view of ['customers', 'history']) {
    const number = '0770000001'
    await page.setViewportSize(view === 'customers' ? { width: 1440, height: 900 } : { width: 390, height: 844 })
    await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/receipt-check.html?view=${view}`)
    if (view === 'customers') {
      await page.getByRole('button', { name: /ESAFE POS Walk-in/ }).click()
      await page.getByRole('button', { name: sample.name, exact: true }).click()
    } else {
      await page.getByPlaceholder(/Invoice no, customer/).fill('0770000001')
      await page.getByRole('button', { name: /POS-001/ }).click()
    }
    await page.getByRole('tab', { name: 'Customer',exact:true }).click()
    await page.getByRole('button', { name: 'Change customer name' }).click()
    const phone = page.getByLabel('Contact number')
    if (view === 'history') {
      assert.equal(await phone.inputValue(), '0770000001')
      await page.getByRole('button', { name: 'Add name', exact: true }).click()
      await page.getByLabel('Customer name (optional)').fill('Nimal')
    } else {
      await phone.fill(number)
    }
    if (output) await page.screenshot({ path: path.join(output, `receipt-customer-editor-${view}.png`) })
    await page.getByRole('button', { name: 'Save details' }).click()
    await page.locator('#receipt-print').getByText(view === 'history' ? `Nimal · ${number}` : number, { exact: true }).waitFor()
    await page.getByRole('button', { name: 'New Sale' }).click()
    await page.getByText(view === 'history' ? 'Nimal' : number, { exact: true }).waitFor()
    console.log('PASS invoice customer editor from', view)
  }
  Object.assign(sample, { can_link_customer: true, can_create_receipt_customer: true })
  const historySearch = page.getByRole('textbox', { name: 'Search history or scan a receipt barcode' })
  await historySearch.fill('')
  await historySearch.pressSequentially(sample.name)
  await historySearch.press('Enter')
  await page.getByRole('img', { name: 'Barcode for invoice ' + sample.name }).waitFor()
  console.log('PASS receipt scan opens the exact invoice in History')
  await page.getByRole('tab', { name: 'Customer',exact:true }).click(); await page.getByRole('button', { name: 'Add customer to invoice' }).click()
  await page.getByRole('button', { name: /Existing member/ }).click()
  await page.locator('#receipt-print').getByText(/Existing member/).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Add customer to invoice' }).count(), 0)
  await page.getByRole('button', { name: 'New Sale' }).click()
  Object.assign(sample, { can_link_customer: true, linked_customer: null, receipt_name: '' })
  matchingMember = false
  await historySearch.press('Enter')
  await page.getByRole('tab', { name: 'Customer',exact:true }).click(); await page.getByRole('button', { name: 'Add customer to invoice' }).click()
  await page.getByRole('button', { name: /Create new customer/ }).click()
  await page.getByRole('button', { name: 'Create and link' }).click()
  await page.locator('#receipt-print').getByText('0770000001', { exact: true }).waitFor()
  console.log('PASS linking an existing customer and creating a phone-only customer from a receipt')
  assert.deepEqual(errors, [], 'Receipt must render without browser errors')
} catch (error) {
  console.error(error)
  process.exitCode = 1
} finally {
  await browser.close()
  await server.close()
}
