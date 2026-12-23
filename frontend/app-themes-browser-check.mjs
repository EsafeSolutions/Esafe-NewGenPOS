import assert from 'node:assert/strict'
import {mkdir} from 'node:fs/promises'
import {createServer} from 'vite'
import {fixture} from './dashboard-fixture.mjs'
const {chromium}=await import('./.label-test-tools/node_modules/playwright/index.mjs')
const server=await createServer({base:'/',cacheDir:'node_modules/.vite-app-themes',server:{host:'127.0.0.1',port:0},plugins:[{name:'theme-check',configureServer(s){s.middlewares.use(async(req,res,next)=>{if(!['/theme-inventory','/theme-dashboard'].includes(req.url))return next();const entry=req.url.endsWith('inventory')?'inventory':'dashboard';res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml(req.url,`<html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module" src="/src/${entry}/main.js"></script></body></html>`))})}}]})
await server.listen()
const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
try{
  const context=await browser.newContext({viewport:{width:390,height:844}}),errors=[]
  await context.route('**/api/method/**',async route=>{const url=new URL(route.request().url()),method=url.pathname.split('.').pop();let message={};if(method==='bootstrap')message=url.pathname.includes('inventory_dashboard')?{profiles:['Till']}:{today:'2026-12-23',companies:['Shop'],profiles:[],access:{quick:true,stock:true,profit:true}};else if(method==='item_check')message={currency:'LKR',price_list:'Retail',price_lists:['Retail'],warehouses:['Main'],can_see_cost:true,note:'Demo stock',items:[{item_code:'RICE',item_name:'Rice',stock_item:true,uom:'Kg',selling_price:75,warehouses:[{warehouse:'Main',available_qty:10,cost_rate:45}]}]};else message=fixture(url.searchParams);await route.fulfill({json:{message}})})
  const inventory=await context.newPage(),dashboard=await context.newPage()
  for(const p of [inventory,dashboard])p.on('pageerror',e=>errors.push(e.message))
  const base='http://127.0.0.1:'+server.httpServer.address().port
  await inventory.goto(base+'/theme-inventory');await inventory.getByRole('heading',{name:'Rice',exact:true}).waitFor()
  await dashboard.goto(base+'/theme-dashboard#/quick');await dashboard.getByRole('button',{name:'More',exact:true}).waitFor()
  const luminance=rgb=>{const c=rgb.match(/[\d.]+/g).slice(0,3).map(Number).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4});return .2126*c[0]+.7152*c[1]+.0722*c[2]}
  const contrast=(a,b)=>{a=luminance(a);b=luminance(b);return(Math.max(a,b)+.05)/(Math.min(a,b)+.05)}
  async function check(page,selector){const colors=await page.locator(selector).first().evaluate(el=>{const style=getComputedStyle(el);return[style.color,style.backgroundColor]});assert.ok(contrast(...colors)>=4.5,`${selector}: ${colors} contrast ${contrast(...colors)}`)}
  await mkdir('../docs/screenshots/app-themes',{recursive:true})
  for(const theme of ['light','lime','blue','white','dark']){
    await inventory.getByRole('button',{name:'Open inventory menu',exact:true}).click()
    await inventory.getByLabel('Theme',{exact:true}).selectOption(theme)
    assert.equal(await inventory.getByLabel('Theme',{exact:true}).locator('option').count(),5)
    await inventory.getByRole('button',{name:'Close inventory menu',exact:true}).click()
    await dashboard.waitForFunction(value=>document.documentElement.dataset.theme===value,theme)
    await check(inventory,'.item-check-search .primary-button')
    await inventory.locator('.item-check-search .primary-button').hover();await check(inventory,'.item-check-search .primary-button')
    await check(inventory,'.item-check input')
    await check(inventory,'.inventory-navigation [aria-current=page]')
    await check(dashboard,'.scope-select select')
    await check(dashboard,'.date-row select')
    await inventory.screenshot({path:`../docs/screenshots/app-themes/inventory-${theme}.png`})
    await dashboard.screenshot({path:`../docs/screenshots/app-themes/dashboard-${theme}.png`})
    assert.ok(await inventory.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    assert.ok(await dashboard.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  }
  await dashboard.getByRole('button',{name:'More',exact:true}).click()
  await dashboard.getByLabel('Theme',{exact:true}).selectOption('blue')
  await inventory.waitForFunction(()=>document.documentElement.dataset.theme==='blue')
  await dashboard.reload();assert.equal(await dashboard.locator('html').getAttribute('data-theme'),'blue')
  assert.deepEqual(errors,[])
  console.log('PASS five app themes, shared selectors, cross-tab sync, reload persistence, mobile layouts and control contrast')
}finally{await browser.close();await server.close()}
