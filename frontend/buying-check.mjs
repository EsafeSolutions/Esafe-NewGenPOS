// Browser workflow checks with local API fixtures; no live accounting writes.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url))
const output = path.join(root, '../docs/screenshots/buying')
await mkdir(output, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><title>Buying workflow check</title></head><body style="overflow:auto">
<header style="height:52px;background:var(--pos-blue);color:white;display:flex;align-items:center;justify-content:space-between;padding:0 20px"><b>ESAFE ERP POS / Buying</b><span>Weerakoon Agro</span></header><div id="app" style="height:calc(100dvh - 52px);display:flex;overflow:hidden"></div><script type="module">
import { createApp } from 'vue'; import { createPinia } from 'pinia'; import BuyingView from '/src/views/BuyingView.vue'; import { useSessionStore } from '/src/stores/session.js'; import '/src/styles.css';
const pinia=createPinia(), session=useSessionStore(pinia); session.posProfile='Main till'; session.company='Weerakoon Agro'; session.currency='LKR'; session.settings.enable_buying=1; session.permissions={buying:true}; window.test={session}; createApp(BuyingView).use(pinia).mount('#app'); window.ready=true;
</script></body></html>`
const server = await createServer({ root, base: '/', server: { port: 0, host: '127.0.0.1', open: false }, plugins: [{ name: 'buying-check', configureServer(s) {
  s.middlewares.use('/buying-check.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/buying-check.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } })
page.setDefaultTimeout(15000)
const errors = [], calls = []
page.on('pageerror', error => errors.push(error.message))
await page.route('https://fonts.googleapis.com/**', route => route.abort())
await page.route('https://fonts.gstatic.com/**', route => route.abort())
let invoiceNumber = 1, balance = 8500, failPayment = false, rejectPayment = false, nativePayments = 0
let canCreateItem = true, canEditPrices = true, sellingPriceList = { name: 'Standard Selling', currency: 'LKR' }, loseItemResponse = false, holdItemCreation = null
const createdItems = []
const suppliers = [{ name: 'SUP-001', supplier_name: 'Greenfield Agri Supplies', supplier_group: 'Agriculture' }, { name: 'SUP-002', supplier_name: 'Lanka Seed Company', supplier_group: 'Agriculture' }]
const invoices = [{ name: 'PINV-0001', posting_date: '2026-11-20', due_date: '2026-12-20', bill_no: 'GF-2947', grand_total: 8500, outstanding_amount: 8500, currency: 'LKR', credit_to: 'Creditors - WA', status: 'Unpaid' }]
const payments = []
const posted = new Map()
let returnNumber = 0, refundNumber = 0, loseRefundResponse = false, loseCreditResponse = false, canApplyCredit = true
const creditAdjustments = []
function allocateCredit(credit, allocations, postingDate) {
  const amount = allocations.reduce((sum, row) => sum + row.amount, 0)
  for (const row of allocations) { const target = invoices.find(invoice => invoice.name === row.name); target.outstanding_amount -= row.amount; if (!target.outstanding_amount) target.status = 'Paid' }
  credit.outstanding_amount += amount
  const result = { name: `CREDIT-ADJ-${creditAdjustments.length + 1}`, total_debit: amount, allocated_amount: amount, posting_date: postingDate, docstatus: 1, credit: credit.name, supplier: 'SUP-001', currency: 'LKR', allocations: allocations.map(row => ({ invoice: row.name, amount: row.amount })) }
  creditAdjustments.unshift(result); return result
}
const item = { name: 'SEED-025', item_name: 'Premium vegetable seed', stock_uom: 'Packet', is_stock_item: 1, last_purchase_rate: 100 }
await page.route('**/api/method/**', async route => {
  const method = route.request().url().split('.').pop(), args = route.request().postDataJSON()
  calls.push({ method, args })
  let message
  if (method === 'options') message = { company: 'Weerakoon Agro', currency: 'LKR', today: '2026-11-26', warehouse: 'Main Stores - WA', warehouses: ['Main Stores - WA', 'Shop - WA'], cost_accounts: ['Freight and handling - WA'], supplier_groups: ['Agriculture'], can_create_supplier: true, can_create_invoice: true, can_create_item: canCreateItem, can_edit_prices: canEditPrices, selling_price_list: canEditPrices ? sellingPriceList : null, item_groups: ['Agriculture'], stock_uoms: ['Kg', 'Packet'], can_pay: true, can_apply_credit: canApplyCredit, payment_modes: [{ name: 'Cash', type: 'Cash', account: 'Cash - WA' }, { name: 'Bank Transfer', type: 'Bank', account: 'Commercial Bank - WA' }, { name: 'Cheque', type: 'Bank', account: 'Commercial Bank - WA' }] }
  if (method === 'search_suppliers') message = suppliers.filter(row => !args.search || `${row.name} ${row.supplier_name}`.toLowerCase().includes(args.search.toLowerCase()))
  if (method === 'create_supplier') { message = { name: 'SUP-003', supplier_name: args.supplier_name, supplier_group: args.supplier_group }; if (!suppliers.some(row => row.name === message.name)) suppliers.push(message) }
  if (method === 'supplier_account') message = { currency: 'LKR', balance: args.supplier === 'SUP-001' ? balance : 0, open_invoices: args.supplier === 'SUP-001' ? invoices.filter(row => row.outstanding_amount > 0) : [], invoices: args.supplier === 'SUP-001' ? invoices : [], payments: args.supplier === 'SUP-001' ? payments : [], credits: args.supplier === 'SUP-001' ? invoices.filter(row => row.outstanding_amount < 0) : [], credit_adjustments: args.supplier === 'SUP-001' ? creditAdjustments : [] }
  if (method === 'search_items') message = [item, ...createdItems].filter(row => `${row.name} ${row.item_name}`.toLowerCase().includes(args.search.toLowerCase()))
  if (method === 'generate_identifier') message = { value: '00999' }
  if (method === 'create_item') {
    if (holdItemCreation) await holdItemCreation
    if ([item, ...createdItems].some(row => row.name === args.item_code)) {
      await route.fulfill({ status: 409, json: { exception: 'DuplicateEntryError: Item code already exists.' } }); return
    }
    createdItems.push({ name: args.item_code, item_name: args.item_name, stock_uom: args.stock_uom, is_stock_item: 1, last_purchase_rate: 0 })
    message = { item_code: args.item_code }
    if (loseItemResponse) { loseItemResponse = false; await route.abort('failed'); return }
  }
  if (method === 'create_invoice') {
    if (!posted.has(args.idempotency_key)) {
      const cost = args.costs.reduce((sum, row) => sum + row.amount, 0)
      const total = args.items.reduce((sum, row) => sum + row.qty * row.rate, 0) + cost
      const invoice = { name: `PINV-${String(++invoiceNumber).padStart(4, '0')}`, posting_date: args.posting_date, due_date: args.due_date, bill_no: args.bill_no, grand_total: total, outstanding_amount: total, currency: 'LKR', credit_to: 'Creditors - WA', status: 'Unpaid', items: args.items, costs: args.costs }
      invoices.unshift(invoice); balance += total
      if (args.apply_available_credit) {
        invoice.credit_applied = 0
        for (const credit of invoices.filter(row => row.outstanding_amount < 0)) {
          const amount = Math.min(invoice.outstanding_amount, -credit.outstanding_amount)
          if (amount > 0) { allocateCredit(credit, [{ name: invoice.name, amount }], args.posting_date); invoice.credit_applied += amount }
        }
      }
      posted.set(args.idempotency_key, invoice)
    }
    message = posted.get(args.idempotency_key)
  }
  if (method === 'return_to_supplier') {
    const source = invoices.find(row => row.name === args.invoice)
    const items = args.items.reduce((sum, row) => sum + row.qty * source.items[0].rate, 0)
    const ratio = items / source.items.reduce((sum, row) => sum + row.qty * row.rate, 0)
    const charges = (source.costs || []).map((row, index) => ({ description: row.description,
      amount: -(args.charges?.find(charge => charge.name === `${source.name}-TAX-${index}`)?.amount ?? row.amount * ratio),
      category: row.kind === 'tax' ? 'Total' : 'Valuation and Total' }))
    const total = items - charges.reduce((sum, row) => sum + row.amount, 0)
    if (args.preview) message = { grand_total: -total, net_total: -items, currency: 'LKR', charges, review_hash: `review-${total}` }
    else {
      if (!posted.has(args.idempotency_key)) {
        balance -= total
        const result = { name: `RETURN-${++returnNumber}`, grand_total: -total, is_return: 1 }
        posted.set(args.idempotency_key, result)
        invoices.unshift({ ...result, credit_to: 'Creditors - WA', currency: 'LKR', posting_date: args.posting_date, status: 'Return', outstanding_amount: -total })
      }
      message = posted.get(args.idempotency_key)
    }
  }
  if (method === 'receive_supplier_refund') {
    if (!posted.has(args.idempotency_key)) {
      const credit = invoices.find(row => row.name === args.invoice)
      if (args.amount > -credit.outstanding_amount) { await route.fulfill({ status: 417, json: { exception: 'ValidationError: Refund exceeds available credit.' } }); return }
      credit.outstanding_amount += args.amount; balance += args.amount
      const result = { name: `REFUND-${++refundNumber}`, payment_type: 'Receive', paid_amount: args.amount,
        paid_from_account_currency: 'LKR', posting_date: args.posting_date, mode_of_payment: args.mode_of_payment }
      payments.unshift(result); posted.set(args.idempotency_key, result)
    }
    message = posted.get(args.idempotency_key)
    if (loseRefundResponse) { loseRefundResponse = false; await route.abort('failed'); return }
  }
  if (method === 'apply_supplier_credit') {
    if (!posted.has(args.idempotency_key)) {
      const source = invoices.find(row => row.name === args.credit)
      const total = args.allocations.reduce((sum, row) => sum + row.amount, 0)
      if (total > -source.outstanding_amount || args.allocations.some(row => row.amount > invoices.find(invoice => invoice.name === row.name).outstanding_amount)) {
        await route.fulfill({ status: 417, json: { exception: 'ValidationError: Supplier credit or invoice balance changed.' } }); return
      }
      posted.set(args.idempotency_key, allocateCredit(source, args.allocations, args.posting_date))
    }
    message = posted.get(args.idempotency_key)
    if (loseCreditResponse) { loseCreditResponse = false; await route.abort('failed'); return }
  }
  if (method === 'supplier_credit_adjustment_details') message = creditAdjustments.find(row => row.name === args.name)
  if (method === 'pay_supplier') {
    if (rejectPayment) { rejectPayment = false; await route.fulfill({ status: 417, contentType: 'application/json', body: JSON.stringify({ exc_type: 'ValidationError', exception: 'ValidationError: Outstanding balance changed. Refresh and try again.' }) }); return }
    if (!posted.has(args.idempotency_key)) {
      nativePayments++
      let left = args.amount
      for (const invoice of [...invoices].sort((a,b) => a.posting_date.localeCompare(b.posting_date))) {
        if (args.invoices.some(row => row.name === invoice.name)) { const take = Math.min(invoice.outstanding_amount, left); invoice.outstanding_amount -= take; left -= take; if (!invoice.outstanding_amount) invoice.status = 'Paid' }
      }
      balance -= args.amount
      const payment = { name: `PAY-${nativePayments}`, payment_type: 'Pay', paid_amount: args.amount, paid_from_account_currency: 'LKR', mode_of_payment: args.mode_of_payment, reference_no: args.reference_no, reference_date: args.reference_date, posting_date: args.posting_date }
      payments.unshift(payment); posted.set(args.idempotency_key, payment)
    }
    message = posted.get(args.idempotency_key)
    if (failPayment) { failPayment = false; await route.abort('failed'); return }
  }
  if (method === 'invoice_details') {
    const invoice = invoices.find(row => row.name === args.name)
    message = { ...invoice, update_stock: 1, supplier: 'SUP-001', items: (invoice.items || [{ item_code: item.name, qty: 85, rate: 100 }]).map((row, index) => ({ ...row, name: `${invoice.name}-ROW-${index}`, item_name: item.item_name, supplier_warranty_days: row.supplier_warranty_days ?? 0, uom: item.stock_uom, valuation_rate: 110 })), costs: (invoice.costs || []).map((row, index) => ({ ...row, name: `${invoice.name}-TAX-${index}`, charge_type: 'Actual', rate: 0, category: row.kind === 'tax' ? 'Total' : 'Valuation and Total' })) }
  }
  await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ message }) })
})

const submitPayment = () => page.getByRole('button', { name: 'Submit supplier payment', exact: true })
const selectInvoice = (name) => page.getByLabel(`Select ${name}`, { exact: true }).check()
async function screenshot(name) {
  await page.screenshot({ path: path.join(output, name), fullPage: true })
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `No page overflow: ${name}`)
}
try {
  await page.goto(`http://127.0.0.1:${server.config.server.port}/buying-check.html`)
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  await page.getByText('Unpaid purchase invoices', { exact: true }).waitFor()
  assert.ok(await page.locator('.buying-workspace').evaluate(el => el.getBoundingClientRect().width >= window.innerWidth - 1), 'Buying fills its flex parent')
  await screenshot('account-desktop.png')
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.getByLabel('Supplier invoice number', { exact: true }).fill('GF-2959')
  await page.getByLabel('Add items', { exact: true }).fill('seed')
  await page.getByRole('button', { name: /Premium vegetable seed/ }).click()
  await page.getByLabel('Quantity for Premium vegetable seed').fill('10')
  await page.getByLabel('Unit cost for Premium vegetable seed').fill('100')
  await page.getByRole('button', { name: 'Add cost', exact: true }).click()
  await page.getByLabel('Description', { exact: true }).fill('Freight')
  await page.getByLabel('Amount', { exact: true }).fill('100')
  assert.match(await page.locator('.summary-total').innerText(), /1,100/)
  assert.match(await page.locator('.valuation-preview').innerText(), /110/)
  for (const value of ['', '-1', 'oops']) {
    await page.getByLabel('Unit cost for Premium vegetable seed').fill(value)
    assert.equal(await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).isDisabled(), true)
  }
  await page.getByLabel('Unit cost for Premium vegetable seed').fill('100')
  // Switching supplier retains separate drafts and does not carry a bill to another supplier.
  await page.getByRole('button', { name: /Lanka Seed Company/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  assert.equal(await page.getByLabel('Supplier invoice number', { exact: true }).inputValue(), '')
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  assert.equal(await page.getByLabel('Supplier invoice number', { exact: true }).inputValue(), 'GF-2959')
  await screenshot('purchase-desktop.png')
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot('purchase-mobile.png')
  await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'PINV-0002' }).waitFor()
  const invoiceCall = calls.find(row => row.method === 'create_invoice')
  assert.deepEqual(invoiceCall.args.items, [{ item_code: 'SEED-025', qty: 10, rate: 100, serial_no: '', batch_no: '', expiry_date: '', manufacturing_date: '', supplier_warranty_days: null }])
  assert.deepEqual(invoiceCall.args.costs, [{ description: 'Freight', account: 'Freight and handling - WA', amount: 100 }])
  assert.equal(balance, 9600)
  await page.getByRole('button', { name: 'Pay supplier', exact: true }).click()
  await page.getByLabel('Payment amount').fill('100')
  await page.getByLabel(/^Pay from/).selectOption('Cash')
  await submitPayment().click()
  await page.getByRole('status').filter({ hasText: 'PAY-1' }).waitFor()
  assert.equal(balance, 9500)
  assert.equal(invoices.find(row => row.name === 'PINV-0002').outstanding_amount, 1000)

  await selectInvoice('PINV-0002')
  await page.getByRole('button', { name: 'Pay supplier', exact: true }).click()
  await page.getByLabel(/^Payment method/).selectOption('Cheque')
  await page.getByLabel(/^Pay from/).selectOption('Cheque')
  await page.getByLabel('Payment amount').fill('300')
  assert.equal(await submitPayment().isDisabled(), true)
  await page.getByLabel('Cheque number', { exact: true }).fill('CHQ-728591')
  await page.getByLabel('Cheque date', { exact: true }).fill('2026-12-01')
  await screenshot('cheque-mobile.png')
  await page.setViewportSize({ width: 1440, height: 1050 })
  await screenshot('cheque-desktop.png')
  await submitPayment().click()
  await page.getByRole('status').filter({ hasText: 'PAY-2' }).waitFor()
  assert.equal(balance, 9200)

  await selectInvoice('PINV-0002')
  await selectInvoice('PINV-0001')
  await page.getByRole('button', { name: 'Pay supplier', exact: true }).click()
  await page.getByLabel(/^Payment method/).selectOption('Bank Transfer')
  await page.getByLabel(/^Pay from/).selectOption('Bank Transfer')
  await page.getByLabel('Payment amount').fill('9201')
  await page.getByLabel('Transfer reference', { exact: true }).fill('TRF-67419')
  assert.equal(await submitPayment().isDisabled(), true)
  await page.getByLabel('Payment amount').fill('9200')
  // A lost response after posting retains the exact request ID for a retry.
  failPayment = true
  await submitPayment().click()
  await page.getByRole('alert').filter({ hasText: 'No connection' }).waitFor()
  const beforeRetry = calls.filter(row => row.method === 'pay_supplier').at(-1)
  assert.equal(await page.getByLabel('Payment amount').isDisabled(), true)
  await page.getByRole('button', { name: 'Refresh balances', exact: true }).click()
  await page.getByText('No unpaid purchase invoices for this supplier.').waitFor()
  await page.getByRole('button', { name: 'Check posting result', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'PAY-3' }).waitFor()
  const afterRetry = calls.filter(row => row.method === 'pay_supplier').at(-1)
  assert.equal(beforeRetry.args.idempotency_key, afterRetry.args.idempotency_key)
  assert.equal(nativePayments, 3)
  assert.equal(balance, 0)
  await page.getByText('No unpaid purchase invoices for this supplier.').waitFor()
  await page.getByRole('button', { name: 'PINV-0002', exact: true }).click()
  await page.locator('.invoice-detail').waitFor()
  assert.match(await page.locator('.invoice-detail').innerText(), /110/)
  await screenshot('settled-desktop.png')
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot('account-mobile.png')

  // Create a missing product without leaving or submitting the supplier draft.
  await page.setViewportSize({ width: 1440, height: 1050 })
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.getByLabel('Supplier invoice number', { exact: true }).fill('GF-EMERGENCY-1')
  await page.getByLabel('Add items', { exact: true }).fill('Emergency rice')
  await page.getByRole('button', { name: 'Create missing item', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Emergency item entry' })
  const createItem = () => dialog.getByRole('button', { name: 'Create and add item', exact: true })
  assert.equal(await dialog.getByLabel('Item name', { exact: true }).inputValue(), 'Emergency rice')
  assert.equal(await createItem().isDisabled(), true)
  await dialog.getByLabel(/^Category/).selectOption('Agriculture')
  await dialog.getByLabel(/^Stock unit/).selectOption('Kg')
  await dialog.getByLabel('Quantity', { exact: true }).fill('2.5')
  await dialog.getByLabel('Unit cost', { exact: false }).fill('125.50')
  await dialog.getByLabel('Standard selling price', { exact: false }).fill('175.50')
  await dialog.getByLabel('Item code', { exact: true }).fill('SEED-025')
  await createItem().click()
  await dialog.getByRole('alert').filter({ hasText: 'already exists' }).waitFor()
  assert.equal(await dialog.getByLabel('Quantity', { exact: true }).inputValue(), '2.5')
  await dialog.getByRole('button', { name: 'Generate item code', exact: true }).click()
  await page.waitForFunction(() => document.querySelector('dialog .identifier-field input').value === '00999')
  await dialog.getByLabel('Barcode (optional)', { exact: true }).fill('8901234567890')
  for (const value of ['', '0', '-1', 'oops', 'Infinity']) {
    await dialog.getByLabel('Quantity', { exact: true }).fill(value)
    assert.equal(await createItem().isDisabled(), true)
    await dialog.getByLabel('Quantity', { exact: true }).fill('2.5')
    await dialog.getByLabel('Unit cost', { exact: false }).fill(value)
    assert.equal(await createItem().isDisabled(), true)
    await dialog.getByLabel('Unit cost', { exact: false }).fill('125.50')
  }
  for (const value of ['0', '-1', 'oops', 'Infinity']) {
    await dialog.getByLabel('Standard selling price', { exact: false }).fill(value)
    assert.equal(await createItem().isDisabled(), true)
  }
  await dialog.getByLabel('Standard selling price', { exact: false }).fill('175.50')
  await dialog.getByText(/Saved to Standard Selling per stock unit \(Kg\)/).waitFor()
  await screenshot('emergency-item-desktop.png')
  await page.setViewportSize({ width: 390, height: 844 })
  assert.ok(await dialog.evaluate(el => {
    const body = el.querySelector('.modal-body'), footer = el.querySelector('.modal-footer')
    return body.scrollHeight > body.clientHeight && body.getBoundingClientRect().bottom <= footer.getBoundingClientRect().top + 1
      && footer.getBoundingClientRect().bottom <= window.innerHeight
  }), 'Mobile form scrolls within its body and leaves the footer visible')
  await dialog.getByLabel('Standard selling price', { exact: false }).scrollIntoViewIfNeeded()
  await screenshot('emergency-item-mobile.png')
  await page.evaluate(() => { test.session.offline = true })
  assert.equal(await createItem().isDisabled(), true)
  await dialog.getByRole('alert').filter({ hasText: 'Connect to the server' }).waitFor()
  await page.evaluate(() => { test.session.offline = false })
  // In-flight saves cannot be submitted twice or cancelled.
  let finishCreation
  holdItemCreation = new Promise(resolve => { finishCreation = resolve })
  const savingRequest = page.waitForRequest(request => request.url().endsWith('.create_item'))
  await createItem().click()
  await savingRequest
  assert.equal(await dialog.getByRole('button', { name: 'Cancel', exact: true }).isDisabled(), true)
  await page.keyboard.press('Escape')
  assert.equal(await dialog.isVisible(), true)
  finishCreation(); holdItemCreation = null
  await dialog.waitFor({ state: 'detached' })
  assert.equal(await page.getByLabel('Quantity for Emergency rice').inputValue(), '2.5')
  assert.equal(await page.getByLabel('Unit cost for Emergency rice').inputValue(), '125.5')
  assert.equal(await page.getByLabel('Supplier invoice number', { exact: true }).inputValue(), 'GF-EMERGENCY-1')
  assert.match(await page.locator('.summary-total').innerText(), /313\.75/)
  assert.equal(calls.filter(row => row.method === 'create_invoice').length, 1, 'Item creation does not post an invoice')
  const created = calls.filter(row => row.method === 'create_item').at(-1).args
  assert.equal(created.pos_profile, 'Main till')
  assert.equal(created.barcode, '8901234567890')
  assert.equal(created.item_code, '00999')
  assert.equal(created.price_list, 'Standard Selling')
  assert.deepEqual(JSON.parse(created.prices), [{ uom: 'Kg', price: 175.5 }], 'Separate selling price is saved per stock unit')
  assert.equal(created.qty, undefined, 'Item creation does not receive stock')
  await page.getByLabel('Quantity for Emergency rice').scrollIntoViewIfNeeded()
  await screenshot('emergency-draft-mobile.png')
  await page.setViewportSize({ width: 1440, height: 1050 })
  await page.locator('.buying-workspace').evaluate(el => { el.scrollTop = 0 })
  await screenshot('emergency-draft-desktop.png')
  await page.getByRole('button', { name: 'Emergency item entry', exact: true }).click()
  await page.keyboard.press('Escape')
  await dialog.waitFor({ state: 'detached' })
  assert.equal(await page.getByRole('button', { name: 'Emergency item entry', exact: true }).evaluate(el => el === document.activeElement), true)
  // An uncertain item save is found by its original code, without automatic recreation.
  await page.getByRole('button', { name: 'Emergency item entry', exact: true }).click()
  await dialog.getByLabel('Item name', { exact: true }).fill('Recovery fertilizer')
  await dialog.getByLabel('Item code', { exact: true }).fill('RECOVER-001')
  await dialog.getByLabel(/^Category/).selectOption('Agriculture')
  await dialog.getByLabel(/^Stock unit/).selectOption('Packet')
  await dialog.getByLabel('Unit cost', { exact: false }).fill('50')
  loseItemResponse = true
  await createItem().click()
  await dialog.getByRole('alert').filter({ hasText: 'may already be saved' }).waitFor()
  assert.equal(await createItem().isDisabled(), true)
  await dialog.getByRole('button', { name: 'Find saved item', exact: true }).click()
  assert.equal(calls.filter(row => row.method === 'create_item').at(-1).args.prices, undefined, 'Blank selling price creates no Item Price')
  await page.getByRole('button', { name: /Recovery fertilizer/ }).click()
  assert.equal(createdItems.filter(row => row.name === 'RECOVER-001').length, 1)
  await page.getByLabel('Unit cost for Recovery fertilizer').fill('50')
  await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'PINV-0003' }).waitFor()
  assert.deepEqual(calls.filter(row => row.method === 'create_invoice').at(-1).args.items,
    [{ item_code: '00999', qty: 2.5, rate: 125.5 }, { item_code: 'RECOVER-001', qty: 1, rate: 50 }].map(row => ({ ...row, serial_no: '', batch_no: '', expiry_date: '', manufacturing_date: '', supplier_warranty_days: null })))

  // Price access is independent of item creation; a missing setup never chooses another list.
  canEditPrices = false
  await page.reload()
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.getByRole('button', { name: 'Emergency item entry', exact: true }).click()
  assert.equal(await dialog.getByLabel('Standard selling price', { exact: false }).isDisabled(), true)
  await dialog.getByLabel('Item name', { exact: true }).fill('No price access item')
  await dialog.getByLabel('Item code', { exact: true }).fill('NOPRICE-001')
  await dialog.getByLabel(/^Category/).selectOption('Agriculture')
  await dialog.getByLabel(/^Stock unit/).selectOption('Kg')
  await dialog.getByLabel('Unit cost', { exact: false }).fill('25')
  await createItem().click()
  await dialog.waitFor({ state: 'detached' })
  assert.equal(calls.filter(row => row.method === 'create_item').at(-1).args.prices, undefined)
  canEditPrices = true; sellingPriceList = null
  await page.reload()
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.getByRole('button', { name: 'Emergency item entry', exact: true }).click()
  assert.equal(await dialog.getByLabel('Standard selling price', { exact: false }).isDisabled(), true)
  await dialog.getByText('Configure an enabled, accessible selling price list on this outlet to set a selling price.').waitFor()
  await page.keyboard.press('Escape')
  sellingPriceList = { name: 'Retail USD', currency: 'USD' }
  await page.reload()
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.getByRole('button', { name: 'Emergency item entry', exact: true }).click()
  assert.equal(await dialog.getByLabel('Standard selling price (USD)', { exact: true }).isEnabled(), true)
  assert.equal(await dialog.getByLabel('Unit cost (LKR)', { exact: true }).isEnabled(), true)
  await page.keyboard.press('Escape')

  // Item creation can be withheld independently of buying/invoice access.
  canCreateItem = false
  await page.reload()
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  assert.equal(await page.getByRole('button', { name: 'Emergency item entry', exact: true }).count(), 0)
  await page.getByLabel('Add items', { exact: true }).fill('Unlisted product')
  await page.getByText('No matching items. Ask a user with item creation access to add the product.').waitFor()
  assert.equal(await page.getByRole('button', { name: 'Create missing item', exact: true }).count(), 0)

  // Receive tracked stock, record warranty and return one serialized unit.
  canCreateItem = true
  Object.assign(item, { has_serial_no: 1, has_batch_no: 1, has_expiry_date: 1, esafepos_supplier_warranty_days: 365 })
  await page.setViewportSize({ width: 1440, height: 1050 })
  await page.reload()
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.getByLabel('Add items', { exact: true }).fill('seed')
  await page.getByRole('button', { name: /Premium vegetable seed/ }).click()
  await page.getByLabel('Quantity for Premium vegetable seed').fill('2')
  await page.getByLabel('Unit cost for Premium vegetable seed').fill('100')
  assert.equal(await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).isDisabled(), true)
  await page.getByLabel('Received serial numbers (one per line)').fill('STOCK-001\nSTOCK-002')
  await page.getByLabel('Batch number', { exact: true }).fill('BATCH-2026')
  await page.getByLabel('Expiry date', { exact: true }).fill('2027-11-26')
  await page.getByLabel('Supplier warranty (days from receipt)').fill('90')
  await screenshot('tracked-purchase-desktop.png')
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot('tracked-purchase-mobile.png')
  await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Stock and supplier balance updated' }).waitFor()
  const tracked = calls.filter(row => row.method === 'create_invoice').at(-1)
  assert.equal(tracked.args.items[0].supplier_warranty_days, 90)
  assert.equal(tracked.args.items[0].expiry_date, '2027-11-26')
  assert.equal(tracked.args.items[0].serial_no, 'STOCK-001\nSTOCK-002')
  await page.getByRole('button', { name: 'Supplier returns', exact: true }).click()
  const sourceName = `PINV-${String(invoiceNumber).padStart(4, '0')}`
  await page.getByRole('button', { name: sourceName, exact: true }).last().click()
  await page.getByLabel(/Return quantity/).fill('1')
  assert.equal(await page.locator('dialog:modal').count(), 1)
  await page.locator('dialog select').first().selectOption('warranty')
  await page.getByLabel('Returned serial numbers (one per line, if tracked)').fill('STOCK-001')
  await page.getByRole('button', { name: 'Review supplier return', exact: true }).click()
  await page.getByRole('button', { name: 'Submit supplier return and credit', exact: true }).waitFor()
  await screenshot('supplier-return-mobile.png')
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
  await page.setViewportSize({ width: 1440, height: 1050 })
  await screenshot('supplier-return-desktop.png')
  const beforeReturn = balance
  await page.getByRole('button', { name: 'Submit supplier return and credit', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Supplier return RETURN-1 submitted' }).waitFor()
  assert.equal(balance, beforeReturn - 100)
  const returned = calls.find(row => row.method === 'return_to_supplier' && !row.args.preview)
  assert.equal(returned.args.return_type, 'warranty')
  assert.equal(returned.args.items[0].qty, 1)
  assert.equal(returned.args.items[0].serial_no, 'STOCK-001')
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()

  // Credit fixed freight and tax directly, then receive a partial cash refund.
  const taxed = invoices.find(row => row.name === 'PINV-0002')
  taxed.costs = [{ description: 'Freight', amount: 100 }, { description: 'VAT', amount: 150, kind: 'tax' }]
  await page.getByRole('button', { name: 'Supplier returns', exact: true }).click()
  await page.getByRole('button', { name: 'PINV-0002', exact: true }).last().click()
  await page.getByLabel(/Return quantity/).fill('2')
  await page.getByLabel('Freight', { exact: true }).fill('10')
  await page.getByRole('button', { name: 'Review supplier return', exact: true }).click()
  await page.getByRole('button', { name: 'Submit supplier return and credit', exact: true }).waitFor()
  assert.match(await page.locator('.return-review').innerText(), /240/)
  assert.match(await page.locator('.return-review').innerText(), /VAT:.*30\.00/)
  await screenshot('tax-freight-return-desktop.png')
  // Changing agreed freight invalidates the prior review.
  await page.getByLabel('Freight', { exact: true }).fill('0')
  assert.equal(await page.getByRole('button', { name: 'Submit supplier return and credit', exact: true }).count(), 0)
  await page.getByRole('button', { name: 'Review supplier return', exact: true }).click()
  await page.getByRole('button', { name: 'Submit supplier return and credit', exact: true }).waitFor()
  assert.match(await page.locator('.return-review').innerText(), /230/)
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot('tax-freight-return-mobile.png')
  await page.getByRole('button', { name: 'Submit supplier return and credit', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Supplier return RETURN-2 submitted' }).waitFor()
  const latestCredit = page.locator('tr').filter({ hasText: 'RETURN-2' }).filter({ has: page.getByRole('button', { name: 'Receive cash refund', exact: true }) })
  await page.evaluate(() => { test.session.registerSession = { name: 'SHIFT-REFUND' }; test.session.permissions.can_cash_in = true })
  await latestCredit.getByRole('button', { name: 'Receive cash refund', exact: true }).click()
  await page.getByLabel('Record this cash entering the current till drawer').check()
  await page.getByLabel('Cash refund amount', { exact: true }).fill('231')
  assert.equal(await page.getByRole('button', { name: 'Confirm cash received', exact: true }).isDisabled(), true)
  await page.getByLabel('Cash refund amount', { exact: true }).fill('50')
  await page.getByRole('button', { name: 'Confirm cash received', exact: true }).scrollIntoViewIfNeeded()
  await screenshot('supplier-cash-refund-mobile.png')
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
  await page.setViewportSize({ width: 1440, height: 1050 })
  await screenshot('supplier-cash-refund-desktop.png')
  const beforeRefund = balance
  loseRefundResponse = true
  await page.getByRole('button', { name: 'Confirm cash received', exact: true }).click()
  await page.getByRole('button', { name: 'Check posting result', exact: true }).waitFor()
  await page.getByRole('button', { name: 'Check posting result', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Supplier cash refund REFUND-1 received' }).waitFor()
  assert.equal(refundNumber, 1)
  assert.equal(calls.find(row => row.method === 'receive_supplier_refund').args.register_session, 'SHIFT-REFUND')
  assert.equal(balance, beforeRefund + 50)
  assert.equal(invoices.find(row => row.name === 'RETURN-2').outstanding_amount, -180)
  await latestCredit.getByRole('button', { name: 'Receive cash refund', exact: true }).click()
  await page.getByRole('button', { name: 'Confirm cash received', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Supplier cash refund REFUND-2 received' }).waitFor()
  assert.equal(invoices.find(row => row.name === 'RETURN-2').outstanding_amount, 0)

  // Apply credit to an unpaid purchase without moving cash; lost responses cannot allocate twice.
  const availableCredit = page.locator('tr').filter({ hasText: 'RETURN-1' }).filter({ has: page.getByRole('button', { name: 'Apply to unpaid invoices', exact: true }) })
  await availableCredit.getByRole('button', { name: 'Apply to unpaid invoices', exact: true }).click()
  await page.getByLabel('Credit amount for PINV-0003', { exact: true }).fill('0')
  await page.getByLabel('Credit amount for PINV-0004', { exact: true }).fill('101')
  assert.equal(await page.getByRole('button', { name: 'Confirm supplier credit adjustment', exact: true }).isDisabled(), true)
  await page.getByLabel('Credit amount for PINV-0004', { exact: true }).fill('40')
  await screenshot('supplier-credit-allocation-desktop.png')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Confirm supplier credit adjustment', exact: true }).scrollIntoViewIfNeeded()
  await screenshot('supplier-credit-allocation-mobile.png')
  const beforeAdjustment = balance, cashCount = payments.length
  loseCreditResponse = true
  await page.getByRole('button', { name: 'Confirm supplier credit adjustment', exact: true }).click()
  await page.getByRole('button', { name: 'Check posting result', exact: true }).waitFor()
  await page.getByRole('button', { name: 'Check posting result', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Supplier credit adjustment CREDIT-ADJ-1 submitted' }).waitFor()
  assert.equal(creditAdjustments.length, 1)
  assert.equal(invoices.find(row => row.name === 'RETURN-1').outstanding_amount, -60)
  assert.equal(invoices.find(row => row.name === 'PINV-0004').outstanding_amount, 160)
  assert.equal(balance, beforeAdjustment)
  assert.equal(payments.length, cashCount)
  await page.getByRole('button', { name: 'CREDIT-ADJ-1', exact: true }).click()
  await page.getByRole('heading', { name: 'CREDIT-ADJ-1', exact: true }).waitFor()
  assert.match(await page.locator('.return-review').innerText(), /PINV-0004/)
  // Carry the unused credit into successive future purchases, retaining excess payable.
  Object.assign(item, { has_serial_no: 0, has_batch_no: 0, has_expiry_date: 0 })
  for (const [cost, applied] of [[40, 40], [50, 20]]) {
    if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
    await page.getByLabel('Add items', { exact: true }).fill('seed')
    await page.getByRole('button', { name: /Premium vegetable seed/ }).click()
    await page.getByLabel('Unit cost for Premium vegetable seed').fill(String(cost))
    await page.getByLabel('Apply available supplier credits to this purchase').check()
    if (cost === 40) {
      await screenshot('future-purchase-credit-mobile.png')
      await page.setViewportSize({ width: 1440, height: 1050 })
      await screenshot('future-purchase-credit-desktop.png')
    }
    await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).click()
    await page.getByRole('status').filter({ hasText: 'Supplier credit applied:' }).waitFor()
    assert.equal(invoices[0].credit_applied, applied)
    assert.equal(invoices[0].outstanding_amount, cost - applied)
  }
  assert.equal(invoices.find(row => row.name === 'RETURN-1').outstanding_amount, 0)
  assert.equal(creditAdjustments.length, 3)
  assert.equal(payments.length, cashCount)
  // Allocation controls respect permissions independently from cash refund access.
  canApplyCredit = false
  await page.reload()
  await page.getByRole('button', { name: /Greenfield Agri Supplies/ }).click()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  assert.equal(await page.getByLabel('Apply available supplier credits to this purchase').count(), 0)

  // New supplier and offline/permission boundaries remain accessible on phones.
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Change supplier', exact: true }).click()
  await page.getByRole('button', { name: 'Add supplier', exact: true }).click()
  await page.getByLabel('Supplier name', { exact: true }).fill('Harvest Freight Services')
  await page.getByLabel(/^Supplier group/).selectOption('Agriculture')
  await page.getByRole('button', { name: 'Save supplier', exact: true }).click()
  await page.getByRole('status').filter({ hasText: 'Harvest Freight Services' }).waitFor()
  if (await page.locator('dialog[open]').count()) await page.getByRole('button', { name: 'Close details', exact: true }).click()
  await page.getByRole('button', { name: 'New purchase invoice', exact: true }).click()
  await page.evaluate(() => { test.session.offline = true })
  await page.getByRole('alert').filter({ hasText: 'cannot be queued offline' }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Submit purchase invoice', exact: true }).isDisabled(), true)
  await page.evaluate(() => { test.session.offline = false; test.session.permissions.buying = false })
  await page.getByRole('alert').filter({ hasText: 'does not have buying access' }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'New purchase invoice', exact: true }).count(), 0)
  assert.deepEqual(errors, [])
  console.log('PASS supplier credit allocations, retry, adjustment history, carry-forward credit on future purchases, permission boundaries, tax/freight review, adjustable freight, partial/full cash refund with retry, tracked receipt with expiry/serial/warranty, partial supplier return and balance credit, purchase with valuation charges, separate supplier drafts, cash/cheque/transfer, partial/full settlement, overpayment guard, lost-response retry, emergency item creation/generation/duplicates/validation/recovery, supplier creation, offline/access controls and desktop/mobile overflow/screenshots')
} finally {
  await browser.close()
  await server.close()
}
