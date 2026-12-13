import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { createServer } from 'vite'
import { fileURLToPath } from 'node:url'
import { cashSuggestions } from './src/cashAmounts.js'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const output = fileURLToPath(new URL('../docs/screenshots/cash-amounts/', import.meta.url))
assert.deepEqual(cashSuggestions(3270, 'LKR'), [3270, 3300, 3500, 4000, 5000])
assert.deepEqual(cashSuggestions(3270.25, 'LKR'), [3270.25, 3280, 3300, 3500, 4000, 5000])
assert.deepEqual(cashSuggestions(10000, 'LKR'), [10000, 10500, 11000, 12000, 15000])
assert.deepEqual(cashSuggestions(12.25, 'USD'), [12.25, 15, 20, 50])
assert.deepEqual(cashSuggestions(0, 'LKR'), [])
assert.deepEqual(cashSuggestions(-10, 'LKR'), [])
assert.deepEqual(cashSuggestions(NaN, 'LKR'), [])
for (const due of [0.01, 20, 100.01, 3270, 9999.99, 100000.25]) {
  const values = cashSuggestions(due, 'LKR')
  assert.equal(values[0], due)
  assert.ok(values.every(value => value >= due))
  assert.equal(new Set(values).size, values.length)
}
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import { createApp } from 'vue'; import { createPinia } from 'pinia';
import PaymentOverlay from '/src/components/PaymentOverlay.vue'; import '/src/styles.css';
import { useCartStore } from '/src/stores/cart.js'; import { useSessionStore } from '/src/stores/session.js';
const pinia = createPinia(), session = useSessionStore(pinia), cart = useCartStore(pinia);
session.currency = new URLSearchParams(location.search).get('currency') || 'LKR'; session.user = 'Cashier'; session.posProfile = 'Till';
session.paymentModes = [{mode_of_payment:'Cash',type:'Cash'}, {mode_of_payment:'Credit Card',type:'Bank'}];
session.settings = {}; session.permissions = {}; session.registerSession = { name: 'SHIFT' };
cart.lines = [{item_code:'TEST', item_name:'Test product', qty:1, price:3270}];
cart.quote = async () => ({payable:3270, currency:session.currency, blocked_modes:{}});
window.cart = cart; window.session = session;
createApp(PaymentOverlay).use(pinia).mount('#app');
</script></body></html>`
const server = await createServer({ root: fileURLToPath(new URL('.', import.meta.url)), base: '/', server: {host:'127.0.0.1',port:0,open:false}, plugins:[{name:'cash-check', configureServer(s) {
  s.middlewares.use('/cash-check.html', async (req,res) => { res.setHeader('Content-Type','text/html'); res.end(await s.transformIndexHtml('/cash-check.html',html)) })
}}] })
await server.listen()
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true})
const page = await browser.newPage({viewport:{width:1440,height:1000}})
const errors = []
page.on('pageerror', error => errors.push(error.message))
await page.route('**/api/method/**', route => route.fulfill({json:{message:{}}}))
const url = `http://127.0.0.1:${server.httpServer.address().port}/cash-check.html`
try {
  await page.goto(url)
  const input = page.getByRole('spinbutton', {name:'Payment amount'})
  await input.waitFor()
  await page.waitForFunction(() => document.querySelector('.tender-input')?.value === '3270')
  assert.equal(await page.locator('.quick-cash button').count(), 4)
  await page.locator('.quick-cash button').last().click()
  assert.equal(await input.inputValue(), '4000')
  await page.keyboard.press('F6')
  await page.locator('.cash-denominations button').nth(1).click()
  assert.equal(await input.inputValue(), '2000')
  await page.locator('.cash-denominations button').nth(1).click()
  assert.equal(await input.inputValue(), '4000')
  assert.match(await page.locator('.cash-count-result').innerText(), /730/)
  await page.getByRole('button', {name:'Clear',exact:true}).click()
  assert.equal(await input.inputValue(), '0')
  await page.locator('.cash-denominations button').first().click()
  await page.getByRole('button', {name:'Cash',exact:true}).click()
  assert.equal(await input.inputValue(), '0')
  await page.goto(url)
  await input.waitFor()
  await page.waitForFunction(() => document.querySelector('.tender-input')?.value === '3270')
  await input.fill('1000')
  await page.getByRole('button', {name:'Cash',exact:true}).click()
  assert.equal(await input.inputValue(), '2270')
  assert.match(await page.locator('.quick-cash button').first().innerText(), /2,270/)
  await page.keyboard.press('F6')
  await page.locator('.cash-denominations button').first().click()
  assert.equal(await input.inputValue(), '5000')
  await page.keyboard.press('Alt+2')
  assert.equal(await input.inputValue(), '0')
  await page.goto(url)
  await input.waitFor()
  await mkdir(output, {recursive:true})
  await page.screenshot({path:output + '/desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  await page.keyboard.press('F6')
  assert.ok(await page.locator('.cash-denominations').evaluate(el => el.scrollWidth <= el.clientWidth))
  await page.locator('.cash-counter').scrollIntoViewIfNeeded()
  await page.screenshot({path:output + '/mobile.png',fullPage:true})
  await page.goto(url + '?currency=USD')
  await input.waitFor()
  assert.equal(await page.locator('.cash-counter').count(), 0)
  assert.deepEqual(errors, [])
  console.log('Cash suggestion boundaries, counting, split tender, card cap and responsive checks passed')
} catch (error) {
  console.error('Page errors:', errors, 'Body:', (await page.locator('body').innerText()).slice(0, 1500))
  throw error
} finally { await browser.close(); await server.close() }

