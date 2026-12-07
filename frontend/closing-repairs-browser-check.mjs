// Closing recovery UI against simulated APIs; no live stock/settings are changed.
import assert from 'node:assert/strict'
import { mkdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url))
const output = path.join(root, '../docs/screenshots/closing-repairs')
await mkdir(output, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="overflow:auto"><div id="app"></div><script type="module">
import { createApp, h } from 'vue'; import { createPinia } from 'pinia';
import ShiftClosingHelp from '/src/components/ShiftClosingHelp.vue'; import SellingPricePolicy from '/src/components/SellingPricePolicy.vue';
import { useSessionStore } from '/src/stores/session.js'; import '/src/styles.css';
const pinia = createPinia(), session = useSessionStore(pinia); session.user = 'Manager'; session.currency = 'LKR'; session.posProfile = 'Showroom';
session.permissions = { is_manager: !new URLSearchParams(location.search).has('cashier') }; window.session = session;
const state = { closing_status: 'Failed', closing_attempts: 30, closing_error: 'Row #9: Selling rate for item Paddy (small) (LS) Feed is lower than its valuation rate. Selling net rate should be atleast 150.0.' };
createApp({ render() { return h('main', { style: 'max-width:900px;padding:24px;margin:auto' }, [h('h1', 'Register closing · REG-0003'), new URLSearchParams(location.search).has('settings') ? h(SellingPricePolicy, { kind: new URLSearchParams(location.search).has('price-updates') ? 'price-updates' : 'validation' }) : h(ShiftClosingHelp, { state, sessionName: 'REG-0003', manager: session.permissions.is_manager })]) } }).use(pinia).mount('#app');
</script></body></html>`
const server = await createServer({ root, base: '/', server: { host: '127.0.0.1', port: 0, open: false }, plugins: [{ name: 'closing-repair-check', configureServer(s) {
  s.middlewares.use('/closing-repair-check.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/closing-repair-check.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true, args: ['--disable-gpu'] })
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } })
const errors = [], calls = []
page.on('pageerror', e => errors.push(e.message))
let policy = 1, priceUpdates = 1, canWrite = true, denyCreate = false
let disabledItems = ['BLOCKED-A', 'BLOCKED-B']
await page.route('**/api/method/**', async route => {
  const method = route.request().url().split('.').pop(), args = route.request().postDataJSON()
  calls.push({ method, args })
  let message
  if (method === 'closing_issues' || method === 'enable_closing_item' || method === 'enable_all_closing_items') {
    if (method === 'enable_closing_item') disabledItems = disabledItems.filter(code => code !== args.item_code)
    if (method === 'enable_all_closing_items') disabledItems = []
    message = { issues: disabledItems.map(code => ({ item_code: code, message: `Item ${code} is disabled`, can_enable: true })), saved_errors: ['Item 00102 is disabled'] }
  }
  else if (method === 'selling_price_policy') message = { enabled: policy, can_write: canWrite }
  else if (method === 'set_selling_price_policy') { assert.equal(args.expected, policy); policy = args.enabled; message = { enabled: policy, can_write: true } }
  else if (method === 'price_update_policy') message = { enabled: priceUpdates, auto_insert_enabled: 1, can_write: canWrite }
  else if (method === 'set_price_update_policy') { assert.equal(args.expected, priceUpdates); priceUpdates = args.enabled; message = { enabled: priceUpdates, auto_insert_enabled: 1, can_write: true } }
  else if (method === 'repair_context') message = { status: 'Closing', can_create: true, can_submit: true, currency: 'LKR', items: [{ item_code: 'PADDY', item_name: 'Paddy (small) (LS) Feed', warehouse: 'Showroom - WA' }] }
  else if (method === 'valuation_preview') message = { item_code: 'PADDY', warehouse: 'Showroom - WA', qty: 10, valuation_rate: 150, posting_date: '2026-12-02', posting_time: '09:59:59', stock_uom: 'Kg', selling_rate: 145 }
  else if (method === 'get_report') message = {
    session: 'REG-0003', company: 'Test Company', pos_profile: 'Showroom', generated_at: '2026-12-05 23:40:00', currency: 'LKR', invoice_count: 76,
    saved_errors: ['Valuation rate for item PADDY is missing.'], notes: [], limitations: 'Read-only preflight. Final ERPNext posting validations are not simulated.',
    rows: [
      { invoice: 'POS-INV-1', item_code: 'PADDY', item_name: '=1+1', warehouse: 'Showroom - WA', posting_date: '2026-12-05', posting_time: '10:30:00', source: 'POS Invoice Item', stock_qty: 5, stock_uom: 'Kg', selling_rate: 280, historical_qty: 0, historical_rate: 0, item_valuation_rate: 0,
        findings: [{ code: 'disabled_item', severity: 'blocker', message: 'Item is disabled.', action: 'Open Item, clear Disabled, and save.', doctype: 'Item', name: 'PADDY' }, { code: 'missing_valuation', severity: 'review', message: 'Historical valuation and Item fallback valuation are both missing or zero.', action: 'Review incoming stock and verified Item valuation.', doctype: 'Item', name: 'PADDY' }] },
      { invoice: 'POS-INV-2', item_code: 'FEED', item_name: 'Feed', warehouse: 'Showroom - WA', posting_date: '2026-12-05', posting_time: '11:30:00', source: 'Packed Item', stock_qty: 2, stock_uom: 'Kg', selling_rate: null, historical_qty: null, historical_rate: null, item_valuation_rate: 0,
        findings: [{ code: 'stock_check_failed', severity: 'unchecked', message: 'Historical stock lookup failed.', action: 'Review Stock Ledger.', doctype: 'Stock Ledger', name: 'FEED' }] },
    ],
  }
  else if (method === 'bulk_valuation_preview') message = { items: ['PADDY', 'FEED'].map(item_code => ({ item_code, warehouse: 'Showroom - WA', qty: 10, valuation_rate: 150, posting_date: '2026-12-02', posting_time: '09:59:59', stock_uom: 'Kg', selling_rate: 100, proposed_rate: 70, value_change: -800 })), skipped: [{ item_code: 'TRACKED', warehouse: 'Showroom - WA', reason: 'Batch item needs ERPNext review.' }] }
  else if (method === 'create_valuation_correction') {
    if (denyCreate) { await route.fulfill({ status: 403, json: { exception: 'PermissionError: Stock adjustment access was removed' } }); return }
    assert.equal(args.valuation_rate, args.reason.startsWith('Manager-approved') ? 70 : 140); assert.equal(args.expected_qty, 10)
    message = { name: args.reason.startsWith('Manager-approved') ? `BULK-${args.item_code}` : 'MAT-RECO-2026-00012', docstatus: 0, qty: 10, valuation_rate: args.valuation_rate }
  } else if (method === 'submit_valuation_correction') message = { name: args.name, docstatus: 1 }
  else if (method === 'retry_closing') message = { status: 'Closing', closing_status: 'Queued' }
  else throw new Error('Unexpected API: ' + method)
  await route.fulfill({ json: { message } })
})
const url = `http://127.0.0.1:${server.httpServer.address().port}/closing-repair-check.html`
try {
  await page.goto(url)
  await page.getByText('Selling price is below cost', { exact: true }).waitFor()
  await page.getByRole('button', { name: 'Enable product · BLOCKED-A' }).waitFor()
  await page.getByRole('button', { name: 'Enable product · BLOCKED-B' }).waitFor()
  await page.getByRole('button', { name: 'Generate ERPNext repair report', exact: true }).click()
  await page.getByText('76 unposted invoices scanned', { exact: false }).waitFor()
  await page.getByText('Historical stock lookup failed.', { exact: false }).waitFor()
  assert.equal(calls.filter(c => /create_|submit_|enable_/.test(c.method)).length, 0, 'report generation is read-only')
  await page.getByLabel('Show findings').selectOption('blocker')
  assert.equal(await page.getByRole('heading', { name: 'Feed · FEED' }).count(), 0)
  await page.getByLabel('Show findings').selectOption('all')
  const downloadEvent = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download repair report (CSV)', exact: true }).click()
  const download = await downloadEvent
  assert.equal(download.suggestedFilename(), 'closing-repair-REG-0003.csv')
  const csv = await readFile(await download.path(), 'utf8')
  assert.ok(csv.includes('"\'=1+1"'), 'formula-like item names must be escaped for spreadsheets')
  assert.ok(csv.includes('POS-INV-2') && csv.includes('Stock%20Ledger') && csv.includes('Saved ERPNext error') && csv.includes('Scan note'))
  await page.screenshot({ path: path.join(output, 'repair-report-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(output, 'repair-report-mobile.png'), fullPage: true })
  await page.screenshot({ path: path.join(output, 'issues-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(output, 'issues-mobile.png'), fullPage: true })
  await page.getByRole('button', { name: 'Enable product · BLOCKED-A' }).click()
  await page.getByRole('button', { name: 'Enable product · BLOCKED-A' }).waitFor({ state: 'detached' })
  assert.deepEqual(disabledItems, ['BLOCKED-B'])
  await page.getByRole('button', { name: 'Enable all affected products', exact: true }).click()
  await page.getByRole('button', { name: 'Enable product · BLOCKED-B' }).waitFor({ state: 'detached' })
  assert.deepEqual(disabledItems, [])
  assert.equal(await page.getByText('76 unposted invoices scanned', {exact:false}).count(), 0, 'item refresh/repair invalidates the previously generated report')
  await page.getByText('No disabled products found in the unposted sales you can access.', { exact: false }).waitFor()
  const savedDetails = page.locator('.shift-help > details')
  await savedDetails.getByText('Item 00102 is disabled', { exact: true }).waitFor()
  assert.equal(await page.locator('.closing-issues li').filter({hasText:'00102'}).count(), 0, 'saved failure is not a live disabled-item finding')
  await page.getByRole('button', { name: 'Refresh issues', exact: true }).click()
  await page.getByText('No disabled products found in the unposted sales you can access.', { exact: false }).waitFor()
  await page.screenshot({ path: path.join(output, 'repaired-items-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1440, height: 1100 })
  await page.screenshot({ path: path.join(output, 'repaired-items-desktop.png'), fullPage: true })
  await page.evaluate(() => { window.session.offline = true })
  assert.equal(await page.getByRole('button', { name: 'Generate ERPNext repair report', exact: true }).isDisabled(), true)
  assert.equal(await page.getByRole('button', { name: 'Resolve price or valuation issue' }).isDisabled(), true)
  await page.evaluate(() => { window.session.offline = false })
  await page.getByRole('button', { name: 'Resolve price or valuation issue' }).click()
  const toggle = page.getByRole('checkbox')
  await toggle.uncheck()
  assert.equal(policy, 1, 'checkbox alone must not mutate the global setting')
  await page.getByRole('button', { name: 'Save validation setting' }).click()
  await page.getByText('Saved', { exact: true }).waitFor()
  assert.equal(policy, 0)
  await page.getByLabel('Item and warehouse from unposted sales').selectOption('0')
  await page.getByRole('button', { name: 'Check historical valuation' }).click()
  await page.getByLabel('Correct valuation per stock unit').fill('140')
  await page.getByLabel('Reason', { exact: true }).fill('Corrected supplier cost confirmed by accounts')
  denyCreate = true
  await page.getByRole('button', { name: 'Create correction draft' }).click()
  await page.getByRole('alert').filter({ hasText: 'Stock adjustment access was removed' }).waitFor()
  assert.equal(await page.getByLabel('Correct valuation per stock unit').inputValue(), '140')
  denyCreate = false
  await page.getByRole('button', { name: 'Create correction draft' }).click()
  await page.getByText('Correction draft ready for review', { exact: false }).waitFor()
  assert.equal(calls.filter(c => c.method === 'submit_valuation_correction').length, 0, 'draft creation must not post stock')
  await page.screenshot({ path: path.join(output, 'repair-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(output, 'repair-mobile.png'), fullPage: true })
  await page.getByRole('button', { name: 'Submit valuation correction' }).click()
  await page.getByText('Valuation correction submitted', { exact: false }).waitFor()
  await page.getByRole('button', { name: 'Check and retry closing', exact: true }).click()
  await page.getByText('Closing retry queued. The register status updates automatically.').waitFor()
  await page.getByRole('button', { name: 'Preview 70% valuations', exact: true }).click()
  await page.getByText('Batch item needs ERPNext review.', { exact: false }).waitFor()
  const beforeBulkSubmit = calls.filter(c => c.method === 'submit_valuation_correction').length
  await page.getByRole('button', { name: 'Create all 70% valuation drafts', exact: true }).click()
  await page.getByRole('link', { name: 'BULK-FEED · Draft' }).waitFor()
  assert.equal(calls.filter(c => c.method === 'submit_valuation_correction').length, beforeBulkSubmit)
  await page.screenshot({ path: path.join(output, 'bulk-valuations-mobile.png'), fullPage: true })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.setViewportSize({ width: 1440, height: 1100 })
  await page.screenshot({ path: path.join(output, 'bulk-valuations-desktop.png'), fullPage: true })
  await page.getByRole('button', { name: 'Submit all valuation corrections', exact: true }).click()
  await page.getByRole('link', { name: 'BULK-FEED · Submitted' }).waitFor()
  assert.equal(calls.filter(c => c.method === 'submit_valuation_correction').length, beforeBulkSubmit + 2)
  await page.goto(url + '?cashier')
  await page.getByText('Selling price is below cost', { exact: true }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Resolve price or valuation issue' }).count(), 0)
  assert.equal(await page.getByRole('button', { name: 'Generate ERPNext repair report' }).count(), 0)
  canWrite = false
  await page.goto(url + '?settings')
  await page.getByText('Changing this setting requires ERPNext Selling Settings write access.').waitFor()
  assert.equal(await page.getByRole('checkbox').isDisabled(), true)
  canWrite = true
  await page.goto(url + '?settings&price-updates')
  await page.getByRole('checkbox').uncheck()
  assert.equal(priceUpdates, 1, 'staging Off does not save until requested')
  await page.getByRole('button', { name: 'Save price update setting' }).click()
  await page.getByText('Saved', { exact: true }).waitFor()
  assert.equal(priceUpdates, 0)
  assert.equal(policy, 0, 'price update switch is separate from selling validation')
  await page.getByText('Recommended: Off', { exact: false }).waitFor()
  await page.screenshot({ path: path.join(output, 'price-updates-mobile.png'), fullPage: true })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.screenshot({ path: path.join(output, 'price-updates-desktop.png'), fullPage: true })
  await page.reload()
  await page.getByRole('checkbox').waitFor()
  assert.equal(await page.getByRole('checkbox').isChecked(), false, 'saved Off survives reload')
  canWrite = false
  await page.reload()
  await page.getByText('Changing this setting requires ERPNext Stock Settings write access.').waitFor()
  assert.equal(await page.getByRole('checkbox').isDisabled(), true)
  assert.deepEqual(errors, [])
  console.log('Closing repair checks passed: manager/offline/permission gates, policy save, draft/review/submit/retry, desktop/mobile layouts.')
} catch (error) { console.error(error); process.exitCode = 1 }
finally { await browser.close(); await server.close() }
