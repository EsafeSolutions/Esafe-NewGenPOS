import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url)), out = path.resolve(root, '../docs/screenshots/inventory-missing-valuation')
await mkdir(out, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">import{createApp,h}from'vue';import InventoryDashboard from'/src/components/InventoryDashboard.vue';import'/src/styles.css';createApp({render:()=>h(InventoryDashboard)}).mount('#app')</script></body></html>`
const server = await createServer({ root, base: '/', server: { host: '127.0.0.1', port: 0, open: false }, plugins: [{ name: 'missing-rates', configureServer(s) { s.middlewares.use('/missing-rates.html', async (req, res) => { res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/missing-rates.html',html)) }) } }] })
await server.listen()
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } }), errors = [], calls = []
page.on('pageerror', e => errors.push(e.message))
await page.route('https://fonts.googleapis.com/**', route => route.abort())
await page.route('https://fonts.gstatic.com/**', route => route.abort())
await page.route('**/api/method/**', async route => {
  const url = new URL(route.request().url()), method = url.pathname.split('.').pop()
  calls.push({method, args:Object.fromEntries(url.searchParams), verb:route.request().method()})
  let message
  if (method === 'bootstrap') message={profiles:['Stores'],today:'2026-12-08'}
  else if (method === 'inventory') message={rows:[],has_more:false,warehouses:['Stores - WA'],company:'Shop',currency:'LKR',price_list:'Retail',price_currency:'LKR',can_adjust:true,can_move:true}
  else if (method === 'missing_item_valuations') message={items:url.searchParams.get('search') ? [] : [{name:'00102',item_name:'Item with no warehouse record',stock_uom:'Kg',valuation_rate:0,disabled:0},{name:'10174',item_name:'Item with positive warehouse valuation',stock_uom:'Kg',valuation_rate:null,disabled:0}],has_more:false,page_size:50,company:'Shop'}
  else throw new Error('Unexpected request: '+method)
  await route.fulfill({json:{message}})
})
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/missing-rates.html`,{waitUntil:'domcontentloaded'})
  const panel=page.locator('.iv-master-check')
  await panel.getByRole('button',{name:'Find missing Item valuation rates',exact:true}).click()
  await panel.getByRole('link',{name:'Open Item in ERPNext'}).first().waitFor()
  assert.equal(await panel.getByRole('link',{name:'Open Item in ERPNext'}).count(),2)
  assert.equal(await panel.getByRole('link',{name:'Open Item in ERPNext'}).first().getAttribute('href'),'/app/item/00102')
  assert.equal(calls.filter(c=>c.method==='missing_item_valuations')[0].verb,'GET')
  assert.equal('warehouse' in calls.filter(c=>c.method==='missing_item_valuations')[0].args,false)
  await page.screenshot({path:path.join(out,'desktop.png'),fullPage:true})
  await page.setViewportSize({width:390,height:844})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  await page.screenshot({path:path.join(out,'mobile.png'),fullPage:true})
  await page.getByPlaceholder('Item name or code').fill('verified')
  assert.equal(await panel.getByRole('link',{name:'Open Item in ERPNext'}).count(),0,'search changes invalidate previous results')
  await panel.getByRole('button',{name:'Find missing Item valuation rates',exact:true}).click()
  await panel.getByText('No missing Item master valuations match this search.',{exact:false}).waitFor()
  assert.equal(calls.filter(c=>c.method==='missing_item_valuations').at(-1).args.search,'verified')
  assert.ok(calls.every(c=>c.verb==='GET'),'diagnostics never post corrections')
  assert.deepEqual(errors,[])
  console.log('Missing valuation checks passed: independent Item scan, native links, scope/search, empty results, no writes, desktop/mobile.')
} catch(error) { console.error(error);process.exitCode=1 }
finally { await browser.close();await server.close() }
