// Real connectivity strip against controlled ERPNext ping responses.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url)), out = path.resolve(root, '../docs/screenshots/connectivity')
await mkdir(out, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp,h,ref} from 'vue';import{createPinia}from'pinia';import ConnectivityStatus from '/src/components/ConnectivityStatus.vue';import{useSessionStore}from'/src/stores/session.js';import{processingOperations}from'/src/processing.js';import{kvSet,saveCatalog,queueSale,queueCount}from'/src/offline.js';import{readCacheStatus}from'/src/cacheStatus.js';import'/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);session.user='fixture';session.offline=false;session.notify=()=>{};session.markOffline=()=>{session.offline=true};session.reconnect=async()=>{window.reconnections++;session.offline=false};window.reconnections=0;window.session=session;window.operations=processingOperations;
session.posProfile='Till';window.esafepos_shell_revision='fixture';window.updateRevision=ref('');window.cacheTest={readCacheStatus,kvSet,saveCatalog,queueSale,queueCount};
Object.defineProperty(navigator.serviceWorker,'controller',{get:()=>({})});
await kvSet('bootstrap',{user:'fixture',pos_profile:'Till'});await saveCatalog([{item_code:'PADDY',item_name:'Paddy'}],{user:'fixture',pos_profile:'Till',saved_at:'2026-12-06T05:00:00Z'});
const cache=await caches.open('esafepos-shell-fixture');await cache.put('/pos',new Response('window.esafepos_shell_revision = "fixture"'));await cache.put('/assets/esafepos/pos/pos.js?v=fixture',new Response('// fixture',{headers:{'Content-Type':'application/javascript'}}));await cache.put('/assets/esafepos/pos/pos.css?v=fixture',new Response('/* fixture */',{headers:{'Content-Type':'text/css'}}));
await cache.put('/assets/esafepos/pos/offline-assets.json',new Response(JSON.stringify(['pos.js','pos.css','chunk-fixture.js'])));await cache.put('/assets/esafepos/pos/chunk-fixture.js',new Response('// language'));
window.app=createApp({render:()=>h('main',[h(ConnectivityStatus),h('header',{style:'background:var(--topbar-bg);color:white;padding:14px;font-weight:700'},'ESAFE ERP POS · Sell'),h('section',{style:'padding:24px'},[h('h1','Weerakoon Agro'),h('p','Till connectivity')])])}).use(pinia).provide('posUpdates',{revision:window.updateRevision});window.app.mount('#app');
</script></body></html>`
const server = await createServer({ root, base: '/', server: { host: '127.0.0.1', port: 0, open: false }, plugins: [{ name: 'connectivity-check', configureServer(s) {
  s.middlewares.use('/connectivity-check.html', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/connectivity-check.html', html)) })
} }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const errors = []
let mode = 'ok', calls = 0
page.on('pageerror', error => errors.push(error.message))
await page.addInitScript(() => { window.networkUp = true;Object.defineProperty(navigator,'onLine',{get:()=>window.networkUp}) })
await page.route('https://fonts.googleapis.com/**', route => route.abort())
await page.route('https://fonts.gstatic.com/**', route => route.abort())
await page.route('**/api/method/esafepos.api.session.ping', async route => {
  calls++
  assert.equal(route.request().postDataJSON()._lang, 'en')
  if (mode === 'down') return route.abort('failed')
  if (mode === 'slow') await new Promise(resolve => setTimeout(resolve, 1650))
  if (mode === 'denied') return route.fulfill({ status: 403, json: { exception: 'PermissionError: Sign in required' } })
  return route.fulfill({ json: { message: { ok: true, user: mode === 'guest' ? 'Guest' : 'fixture' } } })
})
const region = page.getByRole('region', { name: 'POS connectivity' })
const button = region.getByRole('button', { name: 'Recheck connection', exact: true })
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/connectivity-check.html`, { waitUntil: 'domcontentloaded' })
  await region.locator('.connectivity-copy strong').filter({hasText:'Connection'}).waitFor()
  await region.getByText('Cache: saved', { exact: true }).waitFor()
  await region.getByText('Cache: saved', { exact: true }).click()
  await region.getByText('Current user and outlet verified', { exact: false }).waitFor()
  await page.screenshot({ path: path.join(out, 'cache-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(out, 'cache-mobile.png'), fullPage: true })
  await region.getByText('Cache: saved', { exact: true }).click()
  await page.setViewportSize({ width: 1440, height: 1000 })
  assert.deepEqual(await page.evaluate(async()=>{
    const test=window.cacheTest;
    await test.queueSale({idempotency_key:'fixture-queued-sale',items:[]});
    const before=await test.queueCount();
    const wrongScope=await test.readCacheStatus({profile:'Other till',user:'fixture'});
    const wrongRevision=await test.readCacheStatus({profile:'Till',user:'fixture',revision:'not-cached'});
    const denied=await test.readCacheStatus({profile:'Till',user:'fixture',read:async()=>{throw Error('Storage denied')}});
    const after=await test.queueCount();
    return {scope:wrongScope.catalogScope,bootstrap:wrongScope.bootstrap,core:wrongRevision.core,error:denied.error,queueKept:before===after&&before===1};
  }),{scope:false,bootstrap:false,core:false,error:true,queueKept:true})
  await page.evaluate(()=>{window.updateRevision.value='next-build'})
  await region.getByText('Cache: update available', { exact: true }).waitFor()
  await page.evaluate(()=>{window.updateRevision.value='';window.session.posProfile='Other till'})
  await region.getByText('Cache: needs checking', { exact: true }).waitFor()
  await page.evaluate(()=>{window.session.posProfile='Till'})
  await region.getByText('Cache: saved', { exact: true }).waitFor()
  assert.equal(await region.getByText('Offline', { exact: true }).count(), 0)
  await page.screenshot({ path: path.join(out, 'online-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.screenshot({ path: path.join(out, 'online-mobile.png'), fullPage: true })
  mode = 'slow'
  await button.click()
  await page.waitForFunction(()=>document.querySelector('.connection-check')?.disabled)
  await page.waitForFunction(()=>!document.querySelector('.connection-check')?.disabled)
  assert.equal(await page.evaluate(() => window.operations.length), 0, 'pings do not show progress popups')
  mode = 'down'
  await button.click()
  await region.getByText('Saved sales will sync automatically.', { exact: true }).waitFor()
  assert.equal(await page.evaluate(() => window.session.offline), true)
  assert.equal(await region.getByText('Check your internet connection', { exact: true }).count(),0,'Server failure alone does not ask the user to check internet')
  await page.screenshot({ path: path.join(out, 'unavailable-mobile.png'), fullPage: true })
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.screenshot({ path: path.join(out, 'unavailable-desktop.png'), fullPage: true })
  mode = 'ok'
  await button.click()
  await region.locator('.connectivity-copy strong').filter({hasText:'Connection'}).waitFor()
  await page.waitForFunction(()=>window.reconnections===1)
  assert.equal(await page.evaluate(() => window.reconnections), 1)
  assert.deepEqual(await page.evaluate(()=>{
    const messages=[];window.session.notify=message=>messages.push(message)
    window.networkUp=true;window.session._internetReminderShown=false;window.session.permissions.settings=true
    window.session.remindInternet();const connected=messages.length
    window.networkUp=false;window.session.remindInternet();window.session.remindInternet()
    window.networkUp=true;window.session._internetReminderShown=false
    return {connected,count:messages.length,message:messages[0]}
  }),{connected:0,count:1,message:'Please check your internet connection. You can continue using this till.'},'Internet reminder is quiet, deduplicated and only shown for detected network loss')
  const beforeOffline = calls
  await page.evaluate(() => { window.networkUp=false;window.dispatchEvent(new Event('offline')) })
  await region.getByText('Check your internet connection', { exact: true }).waitFor()
  await button.click()
  assert.equal(calls, beforeOffline, 'known network loss does not issue a ping')
  await page.evaluate(() => { window.networkUp=true;window.dispatchEvent(new Event('online')) })
  await region.getByText('Saved sales will sync automatically.', { exact: true }).waitFor()
  await button.click()
  await region.locator('.connectivity-copy strong').filter({hasText:'Connection'}).waitFor()
  for (const response of ['guest','denied']) {
    mode = response
    await button.click()
    await region.getByText('Check sign-in', { exact: true }).waitFor()
  }
  const beforeUnmount = calls
  await page.evaluate(() => { window.app.unmount();window.dispatchEvent(new Event('online'));document.dispatchEvent(new Event('visibilitychange')) })
  await page.waitForTimeout(100)
  assert.equal(calls, beforeUnmount, 'event listeners are removed on unmount')
  assert.deepEqual(errors, [])
  console.log('Connectivity/cache checks passed: cache revision/scope/update states, storage errors, queued-sale preservation, online/slow/offline/recovery/auth states, cleanup and desktop/mobile.')
} catch (error) { console.error(error); process.exitCode = 1 }
finally { await browser.close(); await server.close() }
