// Responsive screenshots of the actual POS shell/catalog/cart with fixture data.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const root=path.dirname(fileURLToPath(import.meta.url)),out=path.join(root,'../docs/screenshots/v8-ui')
await mkdir(out,{recursive:true})
const html=`<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp} from 'vue';import {createPinia} from 'pinia';import {createRouter,createMemoryHistory} from 'vue-router';
import App from '/src/App.vue';import SellView from '/src/views/SellView.vue';import {useSessionStore} from '/src/stores/session.js';import {useCartStore} from '/src/stores/cart.js';import {useCatalogStore} from '/src/stores/catalog.js';import {useHelpStore} from '/src/stores/help.js';import {printManager} from '/src/printing/index.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),cart=useCartStore(pinia),catalog=useCatalogStore(pinia);
session.loaded=true;session.user='manager';session.userFullname='Arshad';session.posProfile='Main counter';session.company='Esafe Store';session.currency='LKR';session.registerSession={name:'REG-TEST',status:'Open',opened_at:'2026-12-15 08:00:00'};session.availableProfiles=['Main counter'];session.permissions={sell:true,settings:true,is_manager:true};session.settings={enable_till_lock:0,show_out_of_stock:1,receipt_template:'Retail',till_languages:['en']};session.bootstrap=async()=>{};session.watchConnection=()=>{};session.notify=()=>{};
for(const key of ['fetch','cacheFullCatalog','cacheCustomers'])catalog[key]=async()=>{};cart.prefetchQuote=()=>{};useHelpStore(pinia).init=()=>{};printManager.resume=async()=>{};
catalog.items=['Premium rice 5 kg','Red lentils 1 kg','Ceylon tea 200 g','Coconut oil 1 L','Brown sugar 1 kg','Fresh milk 1 L','Wheat flour 1 kg','Sea salt 400 g'].map((name,i)=>({item_code:'ITEM-'+i,item_name:name,stock_uom:'Nos',is_stock_item:1,actual_qty:24+i,price:[1850,420,680,950,390,540,280,120][i]}));
cart.lines=[{...catalog.items[0],qty:1},{...catalog.items[2],qty:2}];
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:SellView}]});await router.push('/');await router.isReady();createApp(App).use(pinia).use(router).mount('#app');window.test={cart,session};window.ready=true;
</script></body></html>`
const server=await createServer({root,base:'/',cacheDir:'node_modules/.vite-v8-ui',server:{port:0,host:'127.0.0.1',hmr:false},plugins:[{name:'ui-polish',configureServer(s){s.middlewares.use('/ui-polish.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/ui-polish.html',html))})}}]})
await server.listen()
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'})
const page=await browser.newPage(),errors=[]
page.on('pageerror',error=>errors.push(error.message))
await page.addInitScript(()=>Object.defineProperty(navigator,'serviceWorker',{value:undefined}))
await page.route('https://fonts.googleapis.com/**',r=>r.abort());await page.route('https://fonts.gstatic.com/**',r=>r.abort())
await page.route('**/api/method/**',r=>r.fulfill({json:{message:{ok:true,user:'manager'}}}))
try {
  await page.setViewportSize({width:1440,height:1000})
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/ui-polish.html`,{waitUntil:'domcontentloaded'})
  await page.waitForFunction(()=>window.ready,{},{timeout:60000})
  await page.locator('.tile').first().waitFor()
  assert.equal(await page.locator('.pos-version').textContent(),'v8.0.5')
  assert.notEqual(await page.locator('.tile').first().evaluate(el=>getComputedStyle(el).boxShadow),'none')
  for(const theme of ['light','dark'])for(const width of [1440,390]){
    await page.setViewportSize({width,height:width===390?844:1000})
    await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme)
    await page.locator('input').first().evaluate(el=>el.blur())
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
    await page.screenshot({path:path.join(out,`sell-${theme}-${width}.png`),fullPage:true})
    if(width===390){
      await page.locator('[data-tour="cart-pay"]').scrollIntoViewIfNeeded()
      const box=await page.locator('[data-tour="cart-pay"]').boundingBox()
      assert.ok(box.y>=0&&box.y+box.height<=844,'Mobile payment action remains reachable')
      await page.screenshot({path:path.join(out,`cart-${theme}-390.png`),fullPage:true})
      await page.locator('.sell').evaluate(el=>{el.scrollTop=0})
    }
  }
  await page.setViewportSize({width:1440,height:1000})
  await page.getByRole('button',{name:'Add Red lentils 1 kg to cart',exact:true}).click()
  assert.equal(await page.evaluate(()=>test.cart.lines.some(line=>line.item_code==='ITEM-1')),true)
  assert.deepEqual(errors,[])
  console.log('PASS v8 POS surfaces, desktop/mobile light/dark screenshots, no overflow and working catalog add')
} finally {await browser.close();await server.close()}
