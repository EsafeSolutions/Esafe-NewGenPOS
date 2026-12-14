// Exercise the real POS/B2B warranty screens with synthetic API responses.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright')
const source = `
import { createApp } from 'vue/dist/vue.esm-bundler.js'
import { createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import WarrantyWorkspace from '/src/components/WarrantyWorkspace.vue'
import ItemWarrantySettings from '/src/components/ItemWarrantySettings.vue'
import B2BView from '/src/views/B2BView.vue'
import { useSessionStore } from '/src/stores/session'
import '/src/styles.css'
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{components:{WarrantyWorkspace,ItemWarrantySettings},template:'<div><WarrantyWorkspace/><section style="padding:20px"><ItemWarrantySettings item-code="PHONE"/></section></div>'}},{path:'/b2b',component:B2BView}]})
const app=createApp({template:'<router-view/>'});app.use(createPinia());app.use(router)
const session=useSessionStore();session.posProfile='Till';session.user='manager@example.com';session.company='Shop';session.offline=false;session.permissions={warranties:true,edit_items:true};session.settings.enable_regular_invoices=true;session.settings.enable_customer_balances=false
window.warrantySession=session;window.warrantyRouter=router
router.push('/').then(()=>app.mount('#app'))
`
const server = await createServer({base:'/',server:{host:'127.0.0.1',port:0},plugins:[{
  name:'warranty-check-fixture',resolveId(id){if(id==='/warranty-fixture.js')return '\0warranty-fixture.js'},load(id){if(id==='\0warranty-fixture.js')return source},
  configureServer(server){server.middlewares.use(async(req,res,next)=>{if(req.url!=='/__warranty_fixture')return next();res.setHeader('Content-Type','text/html');res.end(await server.transformIndexHtml(req.url,'<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><main id="app"></main><script type="module" src="/warranty-fixture.js"></script></body></html>'))})},
}]})
let browser
const claim = {name:'WRN-0001',modified:'revision-1',customer:'CUST-1',item_code:'PHONE',item_name:'Smartphone',serial_no:'PHONE-SN-001',status:'Open',complaint_date:'2026-12-14',complaint:'Display stops responding.',warranty_expiry_date:'2027-12-01',esafepos_warranty_start:'2026-12-01',esafepos_source_type:'POS Invoice',esafepos_source_name:'POS-001',esafepos_source_row:'ROW-1',esafepos_service_stage:'Received',esafepos_supplier:'Device Distributors',esafepos_supplier_start:'2026-11-15',esafepos_supplier_end:'2028-11-14',esafepos_replacement_policy:'New warranty from replacement sale date',resolution_details:'',history:[{creation:'2026-12-14 10:00',comment_by:'Manager',content:'Warranty claim received'}]}
const options={company:'Shop',today:'2026-12-14',can_create:true,can_update:true,can_configure:true,stages:['Received','Diagnosing','Awaiting supplier','Repairing','Ready for collection','Closed','Cancelled'],outcomes:['Repaired','Replaced','Refunded','Rejected']}
const updates=[], creations=[], settings=[]
let lostUpdate=true
try {
  await server.listen()
  browser=await chromium.launch({channel:'chrome',headless:true})
  const page=await browser.newPage({viewport:{width:1440,height:1100}})
  const errors=[];page.on('pageerror',e=>errors.push(e.message))
  page.on('console',message=>{if(message.type()==='error'&&!message.text().includes('ERR_FAILED'))console.error(message.text())})
  await page.route('**/api/method/**',async route=>{
    const method=route.request().url().split('/').pop(),args=route.request().postDataJSON()
    let message={}
    if(method==='esafepos.api.warranties.get_context')message=options
    else if(method==='esafepos.api.warranties.list_claims')message={items:[claim],has_more:false}
    else if(method==='esafepos.api.warranties.get_claim')message=claim
    else if(method==='esafepos.api.warranties.lookup')message={items:[{source_type:'POS Invoice',source_name:'POS-001',source_row:'ROW-1',serial_no:'PHONE-SN-001',item_code:'PHONE',item_name:'Smartphone',customer:'CUST-1',customer_name:'Ayesha Trading',start_date:'2026-12-01',end_date:'2027-12-01',covered:true,warranty_days:365,supplier:'Device Distributors',supplier_end:'2028-11-14',supplier_covered:true,terms:'Manufacturing defects; physical damage excluded.'}],truncated:false}
    else if(method==='esafepos.api.warranties.create_claim'){creations.push(args);message=claim}
    else if(method==='esafepos.api.warranties.update_claim'){
      updates.push(args)
      if(lostUpdate){lostUpdate=false;await route.abort('failed');return}
      claim.modified='revision-2';claim.status='Closed';claim.esafepos_service_stage='Closed';claim.esafepos_outcome=args.values.outcome;claim.resolution_details=args.values.resolution_details;claim.esafepos_return_name=args.values.return_name;claim.esafepos_replacement_name=args.values.replacement_name;claim.esafepos_replacement_serial=args.values.replacement_serial;message=claim
    }
    else if(method==='esafepos.api.warranties.item_settings')message={item_code:'PHONE',has_serial_no:true,warranty_days:365,supplier_warranty_days:730,terms:'Manufacturing defects',can_edit:true}
    else if(method==='esafepos.api.warranties.save_item_settings'){settings.push(args);message={...args,can_edit:true}}
    else if(method==='esafepos.api.b2b.get_context')message={company:'Shop',currency:'LKR',today:'2026-12-14',kinds:{'Sales Invoice':{read:true,create:true},Quotation:{read:true},'Sales Order':{read:true},'Delivery Note':{read:true}},can_pay:false,payment_modes:[],warehouses:['Stores']}
    else if(method==='esafepos.api.customers.customer_detail')message={name:'CUST-1',customer_name:'Ayesha Trading'}
    else if(method==='esafepos.api.b2b.customer_options')message={}
    else if(method==='esafepos.api.b2b.list_documents')message={items:[],has_more:false}
    await route.fulfill({json:{message}})
  })
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port+'/__warranty_fixture')
  await page.getByLabel('Serial or invoice number',{exact:true}).fill('PHONE-SN-001')
  await page.getByRole('button',{name:'Find',exact:true}).click()
  await page.getByText('Under Warranty',{exact:true}).waitFor()
  await page.getByRole('button',{name:'Receive claim',exact:true}).click()
  await page.getByLabel('Fault / customer complaint').fill('Display stops responding.')
  await page.getByRole('button',{name:'Create claim',exact:true}).click()
  await page.getByLabel('Service stage',{exact:true}).waitFor()
  assert.equal(creations.length,1)
  assert.equal(creations[0].source_row,'ROW-1')
  await page.getByLabel('Service stage',{exact:true}).selectOption('Awaiting supplier')
  await page.getByLabel('Supplier claim reference').fill('SUP-RMA-0045')
  const dir=new URL('../docs/screenshots/warranties/',import.meta.url);await mkdir(dir,{recursive:true})
  await page.screenshot({path:fileURLToPath(new URL('pos-desktop.png',dir)),fullPage:true})
  await page.setViewportSize({width:390,height:844})
  await page.screenshot({path:fileURLToPath(new URL('pos-mobile.png',dir)),fullPage:true})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Mobile warranty page must not overflow')
  await page.getByLabel('Service stage',{exact:true}).selectOption('Closed')
  await page.getByLabel('Outcome',{exact:true}).selectOption('Replaced')
  await page.getByLabel('Return type',{exact:true}).selectOption('POS Invoice')
  await page.getByLabel('Submitted return number').fill('RET-001')
  await page.getByLabel('Replacement sale type').selectOption('Sales Invoice')
  await page.getByLabel('Submitted replacement sale',{exact:true}).fill('SI-REPLACE-001')
  await page.getByLabel('Replacement serial number').fill('PHONE-SN-002')
  await page.getByLabel('Assessment / resolution notes').fill('Replaced with a new unit. New full warranty from replacement sale date.')
  await page.getByRole('button',{name:'Save claim progress'}).click()
  await page.getByRole('button',{name:'Check and retry saved request'}).waitFor()
  assert.equal(await page.getByLabel('Service stage',{exact:true}).isDisabled(),true)
  await page.getByRole('button',{name:'Check and retry saved request'}).click()
  await page.getByText('PHONE-SN-002',{exact:false}).waitFor()
  assert.equal(updates.length,2)
  assert.equal(updates[0].request_id,updates[1].request_id)
  assert.deepEqual(updates[0].values,updates[1].values)
  assert.equal(claim.esafepos_warranty_start,'2026-12-01')
  await page.getByLabel('Customer warranty days').fill('180')
  await page.getByRole('button',{name:'Save warranty settings'}).click()
  await page.waitForFunction(()=>document.querySelector('.item-warranty input[type=number]')?.value==='180')
  assert.equal(settings.length,1)
  await page.evaluate(()=>window.warrantyRouter.push('/b2b?tab=warranties&customer=CUST-1'))
  await page.getByRole('heading',{name:'ESAFE B2B MODULE'}).waitFor()
  await page.getByRole('heading',{name:'Find warranty',exact:true}).waitFor()
  await page.getByRole('button',{name:'WRN-0001',exact:false}).click()
  await page.getByText('PHONE-SN-002',{exact:false}).waitFor()
  await page.screenshot({path:fileURLToPath(new URL('b2b-mobile.png',dir)),fullPage:true})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Mobile B2B warranty page must not overflow')
  await page.setViewportSize({width:1440,height:1100})
  await page.screenshot({path:fileURLToPath(new URL('b2b-desktop.png',dir)),fullPage:true})
  await page.evaluate(()=>{window.warrantySession.offline=true})
  await page.getByText('Warranties need a connection. Current entries remain here for retry.').waitFor()
  assert.equal(await page.getByRole('button',{name:'Find',exact:true}).isDisabled(),true)
  assert.deepEqual(errors,[])
  console.log('Warranty POS/B2B: lookup, intake, progress, replacement links, lost-response retry, item setup, offline controls and desktop/mobile layouts passed.')
} finally {await browser?.close();await server.close()}
