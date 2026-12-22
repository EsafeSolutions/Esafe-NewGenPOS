// Real Vue screens and IndexedDB with synthetic products/API responses only.
import assert from 'node:assert/strict'
import { readFile, mkdir } from 'node:fs/promises'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const shellCss = (await readFile('./src/App.vue', 'utf8')).match(/<style scoped>([\s\S]*?)<\/style>/)[1]
const products = ['Basmati rice 1 kg', 'Red lentils 500 g', 'Ceylon tea 100 g', 'Coconut milk 400 ml', 'Brown sugar 1 kg', 'Sea salt 500 g', 'Rolled oats 500 g', 'Ground coffee 200 g', 'Sunflower oil 1 L', 'Wholegrain flour 1 kg', 'Black pepper 100 g', 'Cinnamon sticks 50 g'].map((name, i) => ({
  item_code: 'GROCERY-' + (i + 1), item_name: name, price: [480, 320, 560, 290, 380, 120, 490, 890, 780, 340, 260, 410][i],
  description: 'Pantry product '+(i+1)+'. Store in a cool, dry place. Reseal after opening.',
  image: i === 0 ? 'data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="180" height="160" viewBox="0 0 180 160"><rect width="180" height="160" fill="#f2f6f4"/><path d="M58 18h64l12 124H46Z" fill="#d5ba83"/><path d="M55 40h70v65H55Z" fill="#287f80"/><text x="90" y="65" text-anchor="middle" fill="white" font-family="sans-serif" font-size="12">Basmati</text><text x="90" y="84" text-anchor="middle" fill="white" font-family="sans-serif" font-size="12">rice</text><text x="90" y="125" text-anchor="middle" fill="#51442c" font-family="sans-serif" font-size="11">1 kg</text></svg>') : '',
  stock_uom: 'Nos', actual_qty: 30 + i, is_stock_item: 1, item_group: 'Grocery', brand: 'Market Pantry',
}))
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>${shellCss}</style></head><body><div id="app"></div><script type="module">
import {createApp,ref} from 'vue';import {createPinia} from 'pinia';import {createRouter,createMemoryHistory} from 'vue-router';
import SellView from '/src/views/SellView.vue';import EsafeLogo from '/src/components/EsafeLogo.vue';import NavRail from '/src/components/NavRail.vue';import HoldConfirm from '/src/components/HoldConfirm.vue';import ExpandSearch from '/src/components/ExpandSearch.vue';import VelocitySlider from '/src/components/VelocitySlider.vue';import UploadProgress from '/src/components/UploadProgress.vue';import OriginTransition from '/src/components/OriginTransition.vue';
import {useSessionStore} from '/src/stores/session';import {useCartStore} from '/src/stores/cart';import {useCatalogStore} from '/src/stores/catalog';import {useFavoritesStore} from '/src/stores/favorites';import {kvGet} from '/src/offline';import {setCurrency} from '/src/format';setCurrency('LKR');import {theme,themeOptions,setTheme} from '/src/theme';import {glide,magnetic,originMenu} from '/src/motion';import '/src/styles.css';import '/src/motion.css';
const pinia=createPinia(),session=useSessionStore(pinia),cart=useCartStore(pinia),catalog=useCatalogStore(pinia),favorites=useFavoritesStore(pinia);
Object.assign(session,{user:'cashier',userFullname:'Sam Fernando',company:'Market Pantry',posProfile:'Main till',loaded:true,currency:'LKR',registerSession:{name:'SHIFT',user:'cashier'},permissions:{sell:true,customers:true,settings:true,buying:true,edit_items:true,history:true},outlets:[{outlet:'Shop::warehouse::Stores',name:'Colombo store',registers:['Main till','Second till'],size:2}]});
Object.assign(session.settings,{enable_regular_invoices:0,enable_quick_keys:0,show_out_of_stock:1,enable_buying:1});session.refreshReportAccess=async()=>{};session.notify=()=>{};
catalog.items=${JSON.stringify(products)};catalog.hasMore=false;catalog.fetch=async()=>{};cart.quote=async()=>({payable:cart.total,blocked_modes:{}});cart.lines=[{...catalog.items[0],qty:2},{...catalog.items[1],qty:1},{...catalog.items[3],qty:1}];
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{template:'<div />'}}]});
createApp({components:{SellView,EsafeLogo,NavRail,HoldConfirm,ExpandSearch,VelocitySlider,UploadProgress,OriginTransition},setup(){const controls=ref(location.search.includes('controls')),tab=ref('one'),confirmed=ref(0),query=ref(''),volume=ref(50),phase=ref('idle'),percent=ref(0),menu=ref(false),anchor=ref(null),nav=ref(false);window.fixture={session,cart,catalog,favorites,kvGet,controls,confirmed,phase,percent};return{controls,tab,confirmed,query,volume,phase,percent,menu,anchor,nav,session,theme,themeOptions,setTheme}},template:
\`<div v-if="!controls" class="shell"><NavRail :mobile-open="nav" @toggle="nav=!nav" @navigate="nav=false"/><div class="main"><header class="topbar"><div class="topbar-left"><button class="lang-pill nav-toggle" aria-label="Open navigation" @click="nav=!nav">☰</button><span class="topbar-title">Sell</span></div><span class="shop-name">Market Pantry</span><div class="topbar-right"><details v-origin class="pos-tools"><summary aria-label="POS tools">Tools</summary><section class="tools-panel"><label>Theme <select aria-label="Theme" :value="theme" @change="setTheme($event.target.value)"><option v-for="option in themeOptions" :value="option.value">{{option.label}}</option></select></label></section></details><span class="fixture-cashier">Sam Fernando</span><div id="sell-header-tools" class="topbar-tools"/></div></header><main class="content"><SellView/></main></div></div>
<main v-else class="motion-fixture"><h1>POS interactions</h1><label class="sound-choice"><input type="checkbox" role="switch" class="squash-switch"/> Ordering sounds</label><HoldConfirm label="Hold to delete" @confirm="confirmed++"/><p role="status">Confirmed: {{confirmed}}</p><div v-glide class="segmented"><button :class="{on:tab==='one'}" @click="tab='one'">Products</button><button :class="{on:tab==='two'}" @click="tab='two'">Store favorites</button></div><button v-magnetic class="btn btn-primary"><span>Save changes</span></button><ExpandSearch v-model="query" label="Search customers" placeholder="Search customers"/><VelocitySlider v-model="volume" :min="0" :max="100" label="Volume" suffix="%"/><UploadProgress :phase="phase" :progress="percent" href="about:blank"/><button ref="anchor" @click="menu=!menu">Open menu</button><OriginTransition :anchor="anchor"><div v-if="menu" class="fixture-menu"><button @click="menu=false">Close menu</button></div></OriginTransition></main>\`}).use(pinia).use(router).directive('glide',glide).directive('magnetic',magnetic).directive('origin',originMenu).mount('#app');window.ready=true;
</script><style>.motion-fixture{padding:40px;display:grid;gap:28px;max-width:650px}.segmented{display:flex;gap:4px;padding:4px;background:var(--surface-2);border:1px solid var(--border);border-radius:12px}.segmented button{padding:10px 20px}.sound-choice{display:flex;gap:12px;align-items:center}.fixture-menu{padding:20px;background:var(--card-bg);border:1px solid var(--border)}@media(max-width:700px){.fixture-cashier{display:none}.shop-name{font-size:12px;max-width:95px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}</style></body></html>`
const server = await createServer({ cacheDir:'node_modules/.vite-pos-motion-check', base: '/', resolve: { alias: [{ find: /^vue$/, replacement: 'vue/dist/vue.esm-bundler.js' }] }, server: { host: '127.0.0.1', port: 0 }, plugins: [{ name: 'pos-motion-fixture', configureServer(s) {
  s.middlewares.use('/motion-check', async (req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(await s.transformIndexHtml('/motion-check', html)) })
} }] })
await server.listen()
const url = `http://127.0.0.1:${server.httpServer.address().port}/motion-check`
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const state = {}, errors = [], out = '../docs/screenshots/pos-motion'
await mkdir(out, { recursive: true })
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  await context.route('https://fonts.googleapis.com/**', route => route.abort())
  await context.route('**/api/method/**', async route => {
    const method = route.request().url().split('/').pop(), args = route.request().postDataJSON() || {}
    let message = {}
    if (method.endsWith('get_favorites')) message = { outlet: 'Shop::warehouse::Stores', states: Object.values(state) }
    else if (method.endsWith('set_favorite')) {
      const row = state[args.item_code] || { item_code: args.item_code, active: 0, revision: 0 }, same = !!row.active === !!args.active
      const conflict = !same && row.revision !== args.expected_revision
      if (!same && !conflict) state[args.item_code] = { ...row, active: args.active, revision: row.revision + 1 }
      message = { state: state[args.item_code] || row, conflict }
    } else if ((method.endsWith('get_items') || method.endsWith('get_favorite_items'))) message = { items: products.filter(item => !args.item_codes || args.item_codes.includes(item.item_code)) }
    else if (method.endsWith('stock_by_warehouse')) message=[{warehouse:'Main store',available_qty:30,is_here:1},{warehouse:'Branch store',available_qty:12}]
    else if (method.endsWith('product_public_link')) message={url:'https://shop.example.test/products/rice'}
    else if (method.endsWith('get_quick_keys')) message = { items: [] }
    await route.fulfill({ json: { message } })
  })
  const page = await context.newPage()
  page.on('pageerror', error => { errors.push(error.message); console.error(error.message) })
  await page.goto(url); await page.waitForFunction(() => window.ready && window.fixture.favorites.ready)
  assert.equal(await page.locator('.cart-heading [data-tour="cart-customer"]').count(),1,'customer action moved into heading')
  assert.equal(await page.locator('.cart-bottom-tools .cart-tools').count(),1,'cart tools moved to bottom')
  assert.equal(await page.locator('.checkout-actions [data-tour="cart-park"]').count(),1,'Park moved beside Pay')
  assert.equal(await page.locator('.checkout-print').count(),1,'Printing moved beside Pay')
  assert.equal(await page.locator('.rail a[href="#/printing"]').count(),0)
  assert.equal(await page.locator('.header-esafe-logo').count(),0,'duplicate header logo removed')
  assert.equal(await page.locator('.sale-overview').count(),0,'Sell overview cards are removed')
  const layout=await page.evaluate(()=>({cart:document.querySelector('.cart').getBoundingClientRect().x,catalog:document.querySelector('.catalog').getBoundingClientRect().x}))
  assert.ok(layout.cart>layout.catalog,'desktop cart is on the right')
  assert.equal(await page.locator('.rail .esafe-logo img').getAttribute('alt'),'ESAFE')
  await page.getByRole('button',{name:'Collapse menu',exact:true}).click()
  await page.locator('.rail-collapsed').waitFor()
  await page.screenshot({path:out+'/menu-collapsed.png',animations:'disabled'})
  await page.getByRole('button',{name:'Expand menu',exact:true}).click()
  const firstLine=page.locator('.line').first()
  const rowHeight=(await firstLine.boundingBox()).height
  await page.getByRole('button',{name:'Increase quantity for Basmati rice 1 kg',exact:true}).click()
  assert.equal(await page.evaluate(()=>window.fixture.cart.lines[0].qty),3)
  await page.getByRole('button',{name:'Decrease quantity for Basmati rice 1 kg',exact:true}).click()
  const quantity=page.getByRole('spinbutton',{name:'Quantity for Basmati rice 1 kg',exact:true})
  await quantity.fill('2.5');await quantity.press('Tab')
  assert.equal(await page.evaluate(()=>window.fixture.cart.lines[0].qty),2.5)
  await quantity.fill('2');await quantity.press('Tab')
  await firstLine.locator('.line-pricing').click()
  const pricing=page.locator('.line-adjust-body')
  await pricing.waitFor({state:'visible'})
  assert.equal(await pricing.isVisible(),true)
  assert.equal(await page.locator('.line-pricing-dialog').count(),0,'no price popup')
  assert.equal((await firstLine.boundingBox()).height,rowHeight,'drawer leaves row height unchanged');assert.ok((await page.locator('.line-editor-drawer').boundingBox()).x<(await firstLine.boundingBox()).x,'editor opens left of basket')
  await firstLine.locator('.line-discount-action').click()
  assert.equal(await page.locator('.adjust-discount').count(),1)
  assert.equal(await pricing.getByLabel('Unit price (LKR)',{exact:true}).isEnabled(),false)
  await page.evaluate(()=>window.fixture.session.permissions.can_change_price=true)
  await pricing.getByLabel('Unit price (LKR)',{exact:true}).fill('500');await pricing.getByLabel('Unit price (LKR)',{exact:true}).press('Tab')
  assert.equal(await page.evaluate(()=>window.fixture.cart.lines[0].price_override),500)
  await pricing.locator('#line-discount-0').fill('10')
  assert.equal(await page.evaluate(()=>window.fixture.cart.lines[0].manual_discount_percent),10)
  await pricing.locator('#line-discount-0').fill('0')
  await pricing.getByRole('button',{name:'Reset price',exact:true}).click()
  await page.screenshot({path:out+'/cart-pricing.png',animations:'disabled'})
  await page.keyboard.press('Escape')
  await pricing.waitFor({state:'detached'})
  assert.equal(await pricing.count(),0)
  assert.equal((await firstLine.boundingBox()).height,rowHeight,'row height stays fixed after editing')
  assert.equal(await page.locator('dialog.line-pricing-dialog').count(),0,'no detached pricing popup')
  await page.evaluate(()=>{window.fixture.savedItems=window.fixture.catalog.items;window.fixture.catalog.items=[];window.fixture.catalog.loading=true})
  await page.locator('.skeleton-tile').first().waitFor()
  assert.equal(await page.locator('.skeleton-tile').count(),12)
  await page.evaluate(()=>{window.fixture.catalog.items=window.fixture.savedItems;window.fixture.catalog.loading=false})
  await page.locator('.tile').first().waitFor()
  await page.evaluate(()=>window.fixture.catalog.loading=true)
  assert.equal(await page.locator('.skeleton-tile').count(),0,'background refresh preserves products')
  await page.evaluate(()=>window.fixture.catalog.loading=false)
  assert.equal(await page.locator('.line-thumbnail img').count(), 1, 'cart uses product image')
  assert.equal(await page.locator('.tile-expand').count(),0)
  const beforeAdd=await page.evaluate(()=>window.fixture.cart.lines[0].qty)
  await page.locator('.tile-add').first().click()
  assert.equal(await page.evaluate(()=>window.fixture.cart.lines[0].qty),beforeAdd+1,'Plus adds directly')
  assert.equal(await page.locator('.item-detail').count(),0,'Plus does not open details')
  await page.locator('.tile-img').first().click()
  await page.getByRole('dialog',{name:'Basmati rice 1 kg',exact:true}).waitFor()
  await page.getByText('Branch store',{exact:true}).waitFor()
  assert.equal(await page.getByRole('link',{name:'Open product page',exact:true}).getAttribute('href'),'https://shop.example.test/products/rice')
  await page.screenshot({path:out+'/descriptive-card.png',animations:'disabled'})
  await page.getByRole('button',{name:'Cancel',exact:true}).click()
  await page.locator('.tile-price').first().click()
  await page.getByRole('dialog',{name:'Basmati rice 1 kg',exact:true}).waitFor()
  await page.getByRole('button',{name:'Cancel',exact:true}).click()
  await page.locator('.tile-favorite').first().click()
  await page.waitForFunction(() => window.fixture.favorites.pendingCount === 0 && window.fixture.favorites.has('GROCERY-1'))
  assert.equal(state['GROCERY-1'].active, 1)
  await page.getByRole('button', { name: 'Store favorites', exact: true }).click()
  assert.equal(await page.locator('.tile').count(), 1)
  await page.getByRole('button', { name: 'Store favorites', exact: true }).click()
  for (const [name, width, height] of [['desktop', 1440, 900], ['tablet', 1024, 768], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height }); await page.screenshot({ path: `${out}/${name}.png`, animations: 'disabled' })
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name + ' horizontal overflow')
    const payBox = await page.locator('[data-tour="cart-pay"]').boundingBox()
    assert.ok(payBox.y + payBox.height <= height, name + ' Pay stays visible')
  }
  await page.getByRole('button',{name:/Show basket/}).click()
  const expandedPay=await page.locator('[data-tour="cart-pay"]').boundingBox()
  assert.ok(expandedPay.y+expandedPay.height<=844,'expanded mobile basket keeps Pay visible')
  await page.getByRole('button',{name:/Hide basket/}).click()
  await page.setViewportSize({ width:1440, height:900 }); await page.evaluate(() => document.documentElement.dataset.theme = 'dark')
  await page.screenshot({ path: `${out}/desktop-dark.png`, animations: 'disabled' })
  for (const choice of ['light','lime','blue','white','dark']) {
    if(!await page.locator('.pos-tools').evaluate(el=>el.open)) await page.locator('.pos-tools > summary').click()
    await page.getByLabel('Theme', {exact:true}).selectOption(choice)
    assert.equal(await page.evaluate(() => localStorage.getItem('esafepos-theme')), choice)
    await page.reload(); await page.waitForFunction(() => window.ready)
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), choice)
    const pay = page.locator('[data-tour="cart-pay"]')
    const checkContrast = async stateName => {
      const result = await pay.evaluate(el => {
        const rgb = value => value.match(/[\d.]+/g).slice(0,3).map(Number)
        const lum = c => c.map(v => {v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0)
        const ratio = (a,b) => (Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05)
        const style=getComputedStyle(el), layer=getComputedStyle(el,'::before')
        const foreground=rgb(style.color), background=rgb(layer.backgroundColor)
        // The glass sheen adds up to 12% white; check both gradient endpoints.
        const sheen=layer.backgroundImage==='none'?background:background.map(v=>v*.88+255*.12)
        return {ratio:Math.min(ratio(foreground,background),ratio(foreground,sheen)),color:style.color,opacity:style.opacity}
      })
      assert.ok(result.ratio>=4.5, choice+' '+stateName+' Pay contrast '+JSON.stringify(result))
      assert.equal(result.opacity,'1',choice+' '+stateName+' remains opaque')
    }
    await page.mouse.move(700,50); await checkContrast('rest')
    await pay.hover(); await checkContrast('hover')
    await page.mouse.down(); await checkContrast('pressed')
    await page.mouse.move(700,50); await page.mouse.up()
    await pay.focus(); await checkContrast('keyboard focus')
    await pay.evaluate(el=>el.disabled=true); await checkContrast('disabled')
    await pay.evaluate(el=>el.disabled=false)
    await page.locator('.line-discount-action').first().click()
    await page.locator('.adjust-discount').first().waitFor({state:'visible'})
    assert.ok(await page.locator('.adjust-discount').first().isVisible(),choice+' discount stays inline')
    await page.locator('.line-adjust-body').getByRole('button',{name:'Done',exact:true}).click()
    await page.locator('.line-adjust-body').waitFor({state:'detached'})
    await page.screenshot({path:out+'/desktop-'+choice+'.png',animations:'disabled'})
    if (choice === 'lime') {
      await page.setViewportSize({width:390,height:844})
      await page.screenshot({path:out+'/mobile-lime.png',animations:'disabled'})
      await page.setViewportSize({width:1440,height:900})
    }
  }
  await page.locator('.pos-tools > summary').click()
  await page.getByLabel('Theme', {exact:true}).selectOption('light')
  await page.evaluate(() => { window.fixture.session.offline = true })
  await page.locator('.tile-favorite').nth(1).click()
  await page.waitForFunction(() => window.fixture.favorites.pendingCount === 1)
  assert.equal(await page.evaluate(() => window.fixture.favorites.pendingCount), 1)
  await page.reload(); await page.waitForFunction(() => window.fixture?.favorites.ready)
  await page.waitForFunction(() => window.fixture.favorites.pendingCount === 0)
  assert.equal(state['GROCERY-2'].active, 1, 'queued edit survives reload and syncs')
  // Two tills disagree after both observed revision 1. Removal remains a tombstone.
  await page.evaluate(() => window.fixture.session.offline = true)
  await page.locator('.tile-favorite').nth(1).click()
  state['GROCERY-2'] = { item_code:'GROCERY-2', active:1, revision:3 }
  await page.evaluate(async () => { window.fixture.session.offline = false; await window.fixture.favorites.sync() })
  await page.getByRole('button', { name:'Apply my choice', exact:true }).waitFor()
  await page.getByRole('button', { name:'Apply my choice', exact:true }).click()
  await page.waitForFunction(() => window.fixture.favorites.pendingCount === 0)
  assert.equal(state['GROCERY-2'].active, 0)
  assert.equal(state['GROCERY-2'].revision, 4)
  const second = await context.newPage(); second.on('pageerror', e => errors.push(e.message))
  await second.goto(url); await second.waitForFunction(() => window.fixture?.favorites.ready)
  await second.evaluate(() => window.fixture.session.offline = true)
  await page.evaluate(() => window.fixture.session.offline = true)
  await Promise.all([page.locator('.tile-favorite').nth(2).click(),second.locator('.tile-favorite').nth(3).click()])
  const queued = await page.evaluate(async () => (await window.fixture.kvGet(window.fixture.favorites.key)).pending)
  assert.ok(queued['GROCERY-3'] && queued['GROCERY-4'], 'two tabs preserve both queued edits')
  await second.close()
  await page.evaluate(async () => { window.fixture.session.offline=false; await window.fixture.favorites.open() })
  // Off-grid favorite stock follows offline sales and survives reloading.
  await page.evaluate(async () => {
    window.fixture.session.offline=true
    window.fixture.catalog.applyStockDelta([{item_code:'GROCERY-1',qty:2}])
    await new Promise(resolve=>setTimeout(resolve,100))
    const saved=await window.fixture.kvGet(window.fixture.favorites.key)
    if(saved.items['GROCERY-1'].actual_qty!==28)throw Error('Favorite stock cache did not update')
    window.fixture.session.offline=false
  })
  await page.keyboard.press('F4'); await page.locator('.pay-overlay').waitFor(); await page.keyboard.press('Escape')
  await page.goto(url + '?controls'); await page.waitForFunction(() => window.ready)
  const hold = page.getByRole('button', { name: /Hold to delete/ })
  await hold.hover(); await page.mouse.down(); await page.waitForTimeout(200); await page.mouse.up(); await page.waitForTimeout(350)
  assert.equal(await page.evaluate(() => window.fixture.confirmed.value), 0)
  await hold.focus()
  for(let attempt=0;attempt<4;attempt++){await page.keyboard.down('Space');await page.waitForTimeout(300);await page.keyboard.up('Space');await page.waitForTimeout(30)}
  assert.equal(await page.evaluate(()=>window.fixture.confirmed.value),0,'short holds cannot accumulate into deletion')
  await page.keyboard.down('Space'); await page.waitForTimeout(1250); await page.keyboard.up('Space')
  assert.equal(await page.evaluate(() => window.fixture.confirmed.value), 1)
  await page.getByRole('button', { name:'Store favorites', exact:true }).click()
  assert.ok(Number.parseFloat(await page.locator('.glide-pill').evaluate(el => el.style.left)) > 0)
  await page.getByRole('button', { name:'Search customers', exact:true }).click(); await page.getByRole('textbox', { name:'Search customers' }).fill('Sam')
  await page.keyboard.press('Escape'); assert.equal(await page.getByRole('textbox', {name:'Search customers'}).inputValue(), '')
  await page.evaluate(() => { window.fixture.phase.value='upload'; window.fixture.percent.value=46 })
  await page.getByRole('progressbar').waitFor(); assert.equal(await page.getByRole('progressbar').getAttribute('aria-valuenow'), '46')
  await page.evaluate(() => window.fixture.phase.value='reading'); assert.equal(await page.getByRole('button', {name:'Reading invoice…'}).isDisabled(),true)
  await page.evaluate(() => window.fixture.phase.value='done'); await page.getByRole('link', {name:'Open file'}).waitFor()
  await page.getByRole('button', {name:'Open menu',exact:true}).click(); await page.getByRole('button', {name:'Close menu'}).waitFor()
  await page.getByRole('button', {name:'Close menu'}).click(); await page.locator('.fixture-menu').waitFor({state:'detached'})
  await page.emulateMedia({reducedMotion:'reduce'}); await page.getByRole('switch').check()
  assert.equal(await page.getByRole('switch').evaluate(el=>getComputedStyle(el,'::before').animationName),'none')
  await page.screenshot({path:`${out}/interactions.png`,animations:'disabled'})
  assert.deepEqual(errors, [])
  console.log('PASS: desktop/tablet/mobile/dark layouts, checkout shortcut, favorite persistence, conflict resolution, cross-tab edits, hold cancellation/keyboard completion, tabs, search, upload states, menu lifecycle, reduced motion.')
} finally { await browser.close(); server.httpServer.closeAllConnections?.(); await server.close() }
