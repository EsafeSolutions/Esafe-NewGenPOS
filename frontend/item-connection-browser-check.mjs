// Item creation/editing must survive network-state changes without saving data.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const root=path.dirname(fileURLToPath(import.meta.url)),out=path.join(root,'../docs/screenshots/item-connection')
await mkdir(out,{recursive:true})
const html=`<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0"><div id="app" style="height:100vh;display:flex"></div><script type="module">
import {createApp,h,ref} from 'vue';import {createPinia} from 'pinia';import ItemsView from '/src/views/ItemsView.vue';
import {useSessionStore} from '/src/stores/session.js';import {useCatalogStore} from '/src/stores/catalog.js';import {useCartStore} from '/src/stores/cart.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),catalog=useCatalogStore(pinia),cart=useCartStore(pinia),section=ref('details');
session.user='manager';session.posProfile='Till A';session.permissions={edit_items:true};session.notify=()=>{};
catalog.fetch=async()=>{};catalog.cacheFullCatalog=async()=>{};cart.reprice=async()=>{};
window.test={session,section};createApp({render:()=>h(ItemsView,{section:section.value})}).use(pinia).mount('#app');
</script></body></html>`
const server=await createServer({root,base:'/',cacheDir:'node_modules/.vite-item-connection-check',server:{port:0,host:'127.0.0.1',hmr:false},plugins:[{name:'item-connection-check',configureServer(s){s.middlewares.use('/item-connection.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/item-connection.html',html))})}}]})
await server.listen()
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'})
const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],calls=[]
let created=null,saved=null
page.on('pageerror',e=>errors.push(e.message))
await page.route('https://fonts.googleapis.com/**',r=>r.abort());await page.route('https://fonts.gstatic.com/**',r=>r.abort())
const detail=()=>({item_code:created?.item_code || 'ITEM-A',item_name:created?.item_name || 'Existing item',stock_uom:'Nos',item_group:'Products',brand:'',description:'',image:'',
  can_edit_item:true,can_edit_prices:true,has_serial_no:false,has_variants:false,is_sales_item:true,is_purchase_item:true,
  price_list:'Wholesale',currency:'LKR',units:[{uom:'Nos',factor:1,price:2.5,active_price:2.5,editable:true}],barcodes:[{barcode:'00987',uom:'Nos'}]})
await page.route('**/api/method/**',async route=>{
  const method=route.request().url().split('/').pop(),args=route.request().postDataJSON();calls.push({method,args})
  let message=[]
  if(method.endsWith('.editor_options'))message={can_create_items:true,can_edit_prices:true,item_groups:['Products'],stock_uoms:['Nos','Box'],uoms:['Nos','Box'],brands:['Brand A'],price_lists:[{name:'Retail',currency:'LKR'},{name:'Wholesale',currency:'LKR'}],default_price_list:'Retail'}
  else if(method.endsWith('.reports.access'))message={insights_reports:{summary:true}}
  else if(method.endsWith('.search_items'))message=[{name:created?.item_code || 'ITEM-A',item_name:created?.item_name || 'Existing item',stock_uom:'Nos',item_group:'Products'}]
  else if(method.endsWith('.item_details'))message=detail()
  else if(method.endsWith('.create_item')){created=args;message={item_code:args.item_code}}
  else if(method.endsWith('.save_item')){saved=args;message={...detail(),item_name:args.item_name || detail().item_name,description:args.description,barcodes:JSON.parse(args.barcodes || '[]')}}
  await route.fulfill({json:{message}})
})
const values=form=>form.locator('input,select,textarea').evaluateAll(fields=>fields.map(field=>({type:field.type,value:field.value,checked:field.checked})))
const mutationCount=()=>calls.filter(({method})=>/\.(create_item|save_item)$/.test(method)).length
try{
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/item-connection.html`)
  await page.getByRole('button',{name:'Add item',exact:true}).click()
  const create=page.locator('.create-item')
  await create.getByLabel('Item code',{exact:true}).fill('00123')
  await create.getByLabel('Item name',{exact:true}).fill('Unsaved new product')
  await create.getByLabel('Category').selectOption('Products')
  await create.getByLabel('Stock unit').selectOption('Nos')
  await create.getByLabel('Brand').selectOption('Brand A')
  await create.getByLabel('Selling price list').selectOption('Wholesale')
  await create.getByPlaceholder('Selling price',{exact:true}).fill('2.5')
  await create.getByRole('button',{name:'Add selling unit',exact:true}).click()
  await create.locator('.create-unit-row select').selectOption('Box')
  await create.getByLabel('Conversion factor',{exact:true}).fill('12')
  await create.getByLabel('Barcode (optional)',{exact:true}).fill('00987')
  await create.getByLabel('Barcode unit').selectOption('Box')
  const before=await values(create)
  const optionReads=calls.filter(({method})=>method.endsWith('.editor_options')).length
  await page.evaluate(()=>test.session.refreshReportAccess())
  assert.deepEqual(await values(create),before,'The background permission refresh must not close or reset Add item')
  assert.equal(calls.filter(({method})=>method.endsWith('.editor_options')).length,optionReads,'Unchanged item access does not restart the editor')
  await page.evaluate(()=>{window.originalCreateForm=document.querySelector('.create-item');test.session.offline=true})
  await page.getByText('Editing items needs a connection.',{exact:true}).waitFor()
  assert.equal(await create.getByRole('button',{name:'Create item',exact:true}).isDisabled(),true)
  assert.deepEqual(await values(create),before)
  assert.equal(await page.evaluate(()=>document.querySelector('.create-item')===window.originalCreateForm),true,'Offline must preserve the same mounted form')
  assert.equal(mutationCount(),0)
  await page.screenshot({path:path.join(out,'create-offline-desktop.png')})
  for(let n=0;n<3;n++){
    await page.evaluate(()=>{test.session.offline=false})
    await page.waitForFunction(()=>!document.querySelector('.create-item fieldset').disabled)
    assert.deepEqual(await values(create),before)
    await page.evaluate(()=>{test.session.offline=true})
    await page.waitForFunction(()=>document.querySelector('.create-item fieldset').disabled)
  }
  await page.evaluate(()=>{test.session.offline=false;test.section.value='inventory'})
  await create.waitFor({state:'hidden'})
  await page.evaluate(()=>{test.section.value='details'})
  await create.waitFor();assert.deepEqual(await values(create),before)
  await create.getByRole('button',{name:'Create item',exact:true}).click()
  await page.locator('.edit-item').waitFor()
  assert.equal(created.item_code,'00123');assert.equal(created.item_name,'Unsaved new product');assert.equal(created.price_list,'Wholesale')
  assert.equal(JSON.parse(created.selling_units)[0].factor,12);assert.equal(JSON.parse(created.prices).find(row=>row.uom==='Box').price,30)
  assert.equal(JSON.parse(created.barcodes)[0].uom,'Box');assert.equal(mutationCount(),1)
  console.log('PASS report permission refresh, outages and tab switches preserve new-item fields; explicit Create submits once')
  const edit=page.locator('.edit-item')
  await edit.getByLabel('Item name',{exact:true}).fill('Changed but not saved')
  await edit.getByLabel('Description',{exact:true}).fill('Keep this description through reconnect')
  await edit.getByLabel('Barcode',{exact:true}).fill('00777')
  await edit.getByPlaceholder('Selling price',{exact:true}).fill('3.75')
  const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jrFAAAAAASUVORK5CYII=','base64')
  await edit.getByLabel('Choose product image',{exact:true}).setInputFiles({name:'test-product.png',mimeType:'image/png',buffer:png})
  const edited=await values(edit)
  await page.evaluate(()=>{test.session.offline=true})
  await page.getByText('Editing items needs a connection.',{exact:true}).waitFor()
  assert.deepEqual(await values(edit),edited)
  assert.equal(await edit.getByRole('button',{name:'Save changes',exact:true}).isDisabled(),true)
  await page.setViewportSize({width:390,height:1000})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  await page.screenshot({path:path.join(out,'edit-offline-mobile.png')})
  await page.evaluate(()=>{test.session.offline=false;test.session.permissions={edit_items:true}})
  await page.waitForFunction(()=>!document.querySelector('.edit-item fieldset').disabled)
  assert.deepEqual(await values(edit),edited)
  assert.equal(await edit.getByLabel('Choose product image',{exact:true}).evaluate(input=>input.files[0].name),'test-product.png')
  assert.equal(mutationCount(),1)
  await edit.getByRole('button',{name:'Save changes',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.edit-item input').value==='Changed but not saved')
  await page.waitForFunction(()=>!document.querySelector('.edit-item fieldset').disabled)
  assert.equal(saved.item_name,'Changed but not saved');assert.equal(saved.description,'Keep this description through reconnect')
  assert.equal(JSON.parse(saved.barcodes)[0].barcode,'00777');assert.equal(saved.prices[0].price,3.75);assert.equal(saved.image_content,png.toString('base64'))
  console.log('PASS existing metadata/prices/barcodes and selected image survive reconnect; saving remains explicit')
  await page.getByRole('button',{name:'Add item',exact:true}).click()
  await create.getByLabel('Item code',{exact:true}).fill('PRIVATE-DRAFT')
  await page.evaluate(()=>{test.session.posProfile='Till B'})
  await page.getByRole('button',{name:'Add item',exact:true}).click()
  assert.equal(await create.getByLabel('Item code',{exact:true}).inputValue(),'')
  await page.evaluate(()=>{test.session.permissions.edit_items=false})
  await page.getByText('You do not have access to the Items editor.',{exact:true}).waitFor()
  assert.equal(await create.count(),0)
  assert.deepEqual(errors,[])
  console.log('PASS changing outlet or revoking item access clears the old editing context; desktop/mobile notice fits')
}catch(error){console.error({errors,body:(await page.locator('body').innerText()).slice(0,1200)});throw error}
finally{await browser.close();await Promise.race([server.close(),new Promise(resolve=>setTimeout(resolve,3000))])}
