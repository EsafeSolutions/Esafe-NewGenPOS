import assert from 'node:assert/strict'
import {createServer} from 'vite'
import {mkdir} from 'node:fs/promises'
const {chromium}=await import('./.label-test-tools/node_modules/playwright/index.mjs')
const server=await createServer({base:'/',cacheDir:'node_modules/.vite-apps-check',server:{host:'127.0.0.1',port:0},plugins:[{name:'apps-fixture',configureServer(s){s.middlewares.use(async(req,res,next)=>{
  const apps=req.url==='/apps-test',inventory=req.url==='/inventory-test'
  if(!apps&&!inventory)return next()
  const script=apps?`import {createApp} from 'vue';import {createPinia} from 'pinia';import {createRouter,createWebHashHistory} from 'vue-router';import Apps from '/src/components/SettingsApps.vue';import '/src/styles.css';const router=createRouter({history:createWebHashHistory(),routes:[{path:'/:pathMatch(.*)*',component:Apps}]});createApp(Apps).use(createPinia()).use(router).mount('#app');`:`import '/src/inventory/main.js'`
  res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml(req.url,`<html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">${script}</script></body></html>`))
})}}]})
await server.listen()
const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
try{
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[]
  let posted=null,adjust=true,warehouseDisabled=false,warehousePost=null
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
  await page.route('**/api/method/**',async route=>{
    const name=new URL(route.request().url()).pathname.split('.').pop()
    if(name==='list_warehouses')return route.fulfill({json:{message:{company:'Shop',can_manage:true,rows:[{name:'Main',warehouse_name:'Main warehouse',disabled:warehouseDisabled?1:0,is_group:0,modified:'v1',parent_warehouse:'All warehouses'}]}}})
    if(name==='warehouse_items')return route.fulfill({json:{message:{currency:'LKR',has_more:false,rows:[{item_code:'RICE',item_name:'Basmati rice',uom:'Kg',actual_qty:10,reserved_qty:0,cost_rate:45,stock_value:450}]}}})
    if(name==='set_disabled'){warehousePost=route.request().postDataJSON();warehouseDisabled=Boolean(warehousePost.disabled);return route.fulfill({json:{message:{name:'Main',disabled:warehouseDisabled?1:0}}})}
    const data=name==='bootstrap'?{profiles:['Till']}:name==='item_check'?{currency:'LKR',warehouses:['Main'],price_lists:['Retail'],price_list:'Retail',can_see_cost:true,note:'Posted warehouse cost',items:[{item_code:'RICE',item_name:'Basmati rice',uom:'Kg',stock_item:true,image:'data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60"><rect width="60" height="60" fill="gold"/></svg>'),selling_price:75,warehouses:[{warehouse:'Main',available_qty:8,cost_rate:45}]}]}:name==='item_stock'?{rows:[{warehouse:'Main',actual_qty:10}],stock_uom:'Kg',can_adjust:adjust}:name==='set_item_quantity'?{name:'REC-1'}:{}
    if(name==='set_item_quantity')posted=route.request().postDataJSON()
    await route.fulfill({json:{message:data}})
  })
  const base='http://127.0.0.1:'+server.httpServer.address().port
  await page.goto(base+'/inventory-test');await page.getByRole('heading',{name:'Basmati rice'}).waitFor()
  assert.equal(await page.locator('.item-check-card img').count(),1)
  await page.getByRole('button',{name:'Manage quantity'}).click()
  await page.getByLabel('Quantity to add').fill('3')
  await page.getByLabel('Reason',{exact:true}).fill('Counted delivery')
  await page.getByRole('button',{name:'Confirm quantity addition'}).click()
  await page.getByText('Quantity updated: REC-1',{exact:true}).waitFor()
  assert.equal(posted.qty,13);assert.equal(posted.expected_qty,10);assert.equal(posted.warehouse,'Main')
  adjust=false;await page.getByRole('button',{name:'Manage quantity'}).click();await page.getByText(/Your account cannot adjust/).waitFor()
  assert.equal(await page.getByRole('button',{name:'Confirm quantity addition'}).count(),0)
  await page.getByRole('button',{name:'Cancel',exact:true}).click()
  await mkdir('../docs/screenshots/settings-apps',{recursive:true})
  await page.screenshot({path:'../docs/screenshots/settings-apps/inventory-desktop.png'})
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'../docs/screenshots/settings-apps/inventory-mobile.png'})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await page.evaluate(()=>window.scrollTo(0,0))
  const nav=page.getByRole('navigation',{name:'Inventory tools'})
  await nav.getByRole('button',{name:'Warehouses',exact:true}).click()
  await page.getByRole('heading',{name:'Main warehouse',exact:true}).waitFor()
  await page.getByRole('button',{name:'Check stock',exact:true}).click()
  await page.getByRole('heading',{name:'Basmati rice',exact:true}).waitFor()
  await page.getByRole('button',{name:'Close',exact:true}).click()
  await page.getByRole('button',{name:'Disable warehouse',exact:true}).click()
  await page.getByRole('button',{name:'Confirm disable',exact:true}).click()
  await page.getByText('Warehouse disabled.',{exact:true}).waitFor()
  assert.equal(warehousePost.expected_modified,'v1');assert.equal(warehousePost.disabled,1)
  await page.screenshot({path:'../docs/screenshots/settings-apps/warehouses-mobile.png'})
  await page.getByRole('button',{name:'Open inventory menu',exact:true}).click()
  await page.getByRole('dialog',{name:'Inventory',exact:true}).waitFor()
  await page.getByRole('dialog',{name:'Inventory',exact:true}).evaluate(el=>Promise.all(el.getAnimations().map(a=>a.finished)))
  await page.screenshot({path:'../docs/screenshots/settings-apps/inventory-menu-mobile.png'})
  await page.keyboard.press('Escape')
  await page.getByRole('button',{name:'Install app',exact:true}).click()
  await page.getByRole('status').filter({hasText:/Add to Home Screen/}).waitFor()
  await page.evaluate(()=>{const event=new Event('beforeinstallprompt');event.prompt=async()=>{window.installPrompted=true};event.userChoice=Promise.resolve({outcome:'accepted'});window.dispatchEvent(event)})
  await page.getByRole('button',{name:'Install app',exact:true}).click()
  assert.equal(await page.evaluate(()=>window.installPrompted),true)
  await page.evaluate(()=>window.dispatchEvent(new Event('appinstalled')))
  await page.getByText('Installed',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'Install app',exact:true}).count(),0)
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await nav.getByRole('button',{name:'Items',exact:true}).click()
  await page.getByRole('heading',{name:'Basmati rice',exact:true}).waitFor()
  await page.goto(base+'/apps-test#/settings?section=apps')
  await page.getByRole('heading',{name:'Terminal Manager',exact:true}).waitFor()
  assert.equal(await page.locator('a[href="/inventory-dashboard"]').count(),1)
  assert.equal(await page.locator('a[href="/dashboard"]').count(),1)
  await page.screenshot({path:'../docs/screenshots/settings-apps/apps-mobile.png'})
  await page.setViewportSize({width:1440,height:900});await page.screenshot({path:'../docs/screenshots/settings-apps/apps-desktop.png'})
  assert.deepEqual(errors,[])
  console.log('Apps directory and inventory image/quantity permissions/browser checks passed')
}finally{await browser.close();await server.close()}

