import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { mkdir } from 'node:fs/promises'
const {chromium} = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html = '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module" src="/src/dashboard/main.js"></script></body></html>'
const server = await createServer({cacheDir:'node_modules/.vite-dashboard-item-check',base:'/',server:{host:'127.0.0.1',port:0},plugins:[{name:'item-check-fixture',configureServer(s){s.middlewares.use('/item-dashboard',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/item-dashboard',html))})}}]})
await server.listen()
const browser = await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
try {
  const page = await browser.newPage({viewport:{width:1440,height:900}}), errors=[],calls=[]
  let cost=true, stock=true
  page.on('pageerror',e=>errors.push(e.message))
  await page.addInitScript(()=>{
    Object.defineProperty(window,'BarcodeDetector',{configurable:true,value:class{static async getSupportedFormats(){return['ean_13']}async detect(){return window.scanValue?[{rawValue:window.scanValue}]:[]}}})
    navigator.mediaDevices.getUserMedia=async()=>{if(window.denyCamera)throw new DOMException('denied','NotAllowedError');const canvas=document.createElement('canvas');canvas.getContext('2d').fillRect(0,0,100,100);window.cameraStream=canvas.captureStream(10);return window.cameraStream}
  })
  await page.route('**/api/method/**',async route=>{
    const url=new URL(route.request().url()),params=url.searchParams;calls.push(url)
    if(url.pathname.endsWith('.bootstrap'))return route.fulfill({json:{message:{today:'2026-12-21',companies:['Shop','Other'],profiles:[{name:'Till',company:'Shop',warehouse:'Main'}],access:{quick:true,stock,profit:cost}}}})
    if(url.pathname.endsWith('.item_check')){
      const search=params.get('search')||'',other=params.get('company')==='Other'
      if(search==='DENIED')return route.fulfill({status:403,json:{}})
      if(search==='FAIL')return route.fulfill({status:503,json:{}})
      const found=/rice|RICE|12345678/.test(search)
      return route.fulfill({json:{message:{currency:'LKR',warehouses:['Main','Branch'],price_lists:['Retail','Wholesale'],price_list:params.get('price_list')||'Retail',can_see_cost:cost,note:'Cost is posted warehouse valuation.',has_more:false,next_start:found?1:0,items:found?[{item_code:other?'OTHER-RICE':'RICE',item_name:other?'Other company rice':'Basmati rice',uom:'Kg',stock_item:true,selling_price:params.get('price_list')==='Wholesale'?60:75,warehouses:[{warehouse:params.get('warehouse')||'Main',available_qty:8,...(cost?{cost_rate:45}:{})}]}]:[]}}})
    }
    await route.fulfill({json:{message:{currency:'LKR',panels:[]}}})
  })
  const url='http://127.0.0.1:'+server.httpServer.address().port+'/item-dashboard#/items?scope=company%3AShop'
  await page.goto(url,{waitUntil:'domcontentloaded'});await page.getByRole('button',{name:'Check item',exact:true}).waitFor()
  assert.equal(await page.getByRole('group',{name:'Transaction source'}).count(),0)
  const input=page.getByLabel('Item name, code or barcode',{exact:true})
  await input.fill('rice');await input.press('Enter');await page.getByRole('heading',{name:'Basmati rice',exact:true}).waitFor()
  assert.ok(await page.getByText('Stock cost / Kg',{exact:true}).count())
  await page.locator('.item-check-options > summary').click()
  await page.getByLabel('Selling price list',{exact:true}).selectOption('Wholesale')
  await page.waitForFunction(()=>document.querySelector('.item-selling strong')?.textContent.includes('60'))
  await input.fill('12345678');await input.press('Enter');await page.getByRole('heading',{name:'Basmati rice',exact:true}).waitFor()
  assert.ok(calls.some(u=>u.searchParams.get('search')==='12345678'))
  await page.locator('.item-check-options').evaluate(el=>el.open=false)
  await mkdir('../docs/screenshots/dashboard-items',{recursive:true})
  await page.screenshot({path:'../docs/screenshots/dashboard-items/desktop.png'})
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'../docs/screenshots/dashboard-items/mobile.png'})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await page.getByLabel('Company or register',{exact:true}).selectOption('company:Other')
  await page.getByRole('heading',{name:'Other company rice',exact:true}).waitFor()
  assert.equal(await page.getByRole('heading',{name:'Basmati rice',exact:true}).count(),0)
  cost=false
  await input.fill('Rice');await input.press('Enter');await page.getByText(/Cost access is required/).waitFor()
  assert.equal(await page.getByText('Stock cost / Kg',{exact:true}).count(),0)
  await input.fill('unknown');await input.press('Enter');await page.getByText(/No accessible items match/).waitFor()
  await input.fill('DENIED');await input.press('Enter');await page.getByRole('alert').waitFor()
  assert.equal(await page.locator('.item-check-card').count(),0)
  await page.getByRole('button',{name:'Scan barcode',exact:true}).click();await page.getByRole('dialog',{name:'Scan item barcode'}).waitFor()
  await page.evaluate(()=>window.scanValue='12345678')
  await page.getByRole('dialog',{name:'Scan item barcode'}).waitFor({state:'hidden'})
  await page.getByRole('heading',{name:'Other company rice',exact:true}).waitFor()
  assert.equal(await page.evaluate(()=>cameraStream.getTracks().every(t=>t.readyState==='ended')),true,'Camera stops after barcode')
  await page.evaluate(()=>{window.scanValue='';window.denyCamera=true})
  await page.getByRole('button',{name:'Scan barcode',exact:true}).click();await page.getByText(/Camera permission was denied/).waitFor()
  await page.getByRole('button',{name:'Close scanner',exact:true}).click()
  await page.evaluate(()=>delete window.BarcodeDetector)
  await page.getByRole('button',{name:'Scan barcode',exact:true}).click();await page.getByText(/Camera scanning is unavailable here/).waitFor()
  await page.getByRole('button',{name:'Close scanner',exact:true}).click()
  stock=false;await page.reload();await page.getByRole('heading',{name:'Quick Check',exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'Item check',exact:true}).count(),0)
  assert.deepEqual(errors,[])
  console.log('PASS mobile item name/code/barcode search, selling list, cost visibility, scope changes, empty/denied results, camera capture/cleanup and fallback, section permissions')
} finally {await browser.close();await server.close()}
