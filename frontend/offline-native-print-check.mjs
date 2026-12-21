// Actual SDK + local PDF + real journals. ERP is blocked; native I/O is test-only.
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { installEsafeTestBridge } from './test-utils/esafeBridge.mjs'
const { chromium }=await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html=`<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp,h,ref,nextTick} from 'vue';import {createPinia} from 'pinia';import {createRouter,createMemoryHistory} from 'vue-router';
import {setAutomaticReceipt} from '/src/printing/autoReceipt.js';import ReceiptModal from '/src/components/ReceiptModal.vue';import {useSessionStore} from '/src/stores/session.js';import {printManager,cashDrawer,nativeReceipt} from '/src/printing/index.js';import {printJournal} from '/src/printing/journal.js';import {useCartStore} from '/src/stores/cart.js';import {listQueue} from '/src/offline.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),cart=useCartStore(pinia);session.loaded=true;session.user='cashier';session.posProfile='Till';session.company='Offline Store';session.currency='LKR';session.invoiceMode='POS Invoice';session.registerSession={name:'SHIFT',status:'Open'};session.permissions={sell:true,can_cash_out:true,can_reprint:true};session.settings={esafe_printing:{silent:true,automatic_receipt:true,receipt_output:'raw',copies:1},receipt_template:'Retail',show_out_of_stock:1};session.paymentModes=[{mode_of_payment:'Cash',type:'Cash'}];session.notify=message=>window.notices.push(message);window.notices=[];
window.up=false;Object.defineProperty(navigator,'onLine',{get:()=>window.up});session.offline=true;
await printManager.resume();await printManager.connect({explicit:true});await printManager.saveBinding('Till',{receipt:'receipt-id'},async()=>{});
setAutomaticReceipt('Till',true);const binding=await printManager.binding('Till');binding.drawer={enabled:true,automatic:true,printerId:'receipt-id',pin:0,onMs:100,offMs:500};await printJournal.saveSetting('binding:Till',binding);
const shown=ref(false),saleKey='offline-test-sale',receipt={offline:true,name:'QUEUED-'+saleKey,idempotency_key:saleKey,doctype:'POS Invoice',pos_profile:'Till',company:'Offline Store',currency:'LKR',customer_name:'Walk-in',posting_date:'2026-12-18',posting_time:'12:00:00',grand_total:100,paid_amount:100,items:[{item_code:'ITEM',item_name:'Cached item',qty:1,rate:100,amount:100}],payments:[{mode_of_payment:'Cash',amount:100}],receipt_settings:{receipt_logo:'/blocked-logo.svg',receipt_branding_mode:'Name and logo'}};
await printJournal.saveSetting('print-image:/blocked-logo.svg','data:image/svg+xml;base64,'+btoa('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12"><rect width="12" height="12"/></svg>'));
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]});await router.push('/');await router.isReady();createApp({render:()=>shown.value?h(ReceiptModal,{receipt,autoPrint:true,onClose:()=>shown.value=false}):h('div','Ready for sale')}).use(pinia).use(router).mount('#app');
window.test={setAutomaticReceipt,session,cart,receipt,printManager,cashDrawer,printJournal,listQueue,nativeReceipt,show:async()=>{shown.value=false;await nextTick();shown.value=true;await nextTick()}};window.ready=true;
</script></body></html>`
const server=await createServer({root:import.meta.dirname,base:'/',cacheDir:'node_modules/.vite-offline-native',server:{port:0,host:'127.0.0.1',hmr:false},plugins:[{name:'offline-native',configureServer(s){s.middlewares.use('/offline-native.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/offline-native.html',html))})}}]})
await server.listen()
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'})
const page=await browser.newPage(),errors=[],api=[]
page.on('pageerror',error=>errors.push(error.message))
await page.addInitScript(installEsafeTestBridge)
await page.route('https://fonts.googleapis.com/**',r=>r.abort());await page.route('https://fonts.gstatic.com/**',r=>r.abort())
let erp='offline'
await page.route('**/api/method/**',r=>{api.push(r.request().url());if(erp==='hang')return;if(erp==='busy')return r.fulfill({status:429,headers:{'Retry-After':'60'},json:{}});return r.abort()})
await page.route('**/blocked-logo.svg',r=>r.abort())
try {
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port+'/offline-native.html',{waitUntil:'domcontentloaded'})
  await page.waitForFunction(()=>window.ready,{}, {timeout:60000})
  const connections = await page.evaluate(()=>testBridge.connections.length)
  await page.evaluate(()=>{ window.dispatchEvent(new Event('offline')); })
  assert.equal(await page.evaluate(()=>testBridge.connections.length),connections,'Internet loss leaves an approved live local connection intact')
  await page.evaluate(()=>{for(const socket of testBridge.sockets)if(socket.readyState===1)socket.close();window.dispatchEvent(new Event('offline'))})
  await page.waitForFunction(previous=>test.printManager.state.connection==='connected'&&testBridge.connections.length>previous,connections, {timeout:15000})
  assert.equal(api.length,0,'Native manager reconnects while internet and ERP remain unavailable')
  await page.evaluate(()=>test.show())
  await page.waitForFunction(()=>testBridge.prints.length===1)
  assert.equal(await page.evaluate(()=>testBridge.prints[0].format),'raw','A saved eligible offline cash sale opens the drawer locally')
  await page.evaluate(()=>{const job=testBridge.jobs[0];job.state='submitted';for(const socket of testBridge.sockets)if(socket.readyState===1)socket.message({event:'job.changed',data:job})})
  await page.waitForFunction(()=>testBridge.prints.length===2)
  assert.equal(await page.evaluate(()=>testBridge.prints[1].format),'pdf','Receipt rendering is local even when the saved ERP output was raw')
  assert.ok(await page.evaluate(()=>atob(testBridge.prints[1].dataBase64).startsWith('%PDF-1.4')),'The native manager receives actual locally generated PDF bytes')
  assert.equal(api.length,0,'Offline receipt and pulse must make zero ERP API requests')
  await page.evaluate(()=>test.show());await page.waitForFunction(()=>!document.querySelector('.receipt-progress'))
  assert.equal(await page.evaluate(()=>testBridge.prints.length),2,'Duplicate receipt callbacks cannot repeat paper or pulse')
  await page.evaluate(()=>test.cashDrawer.open({profile:'Till',user:'cashier',mode:'manual',reference:{doctype:'POS Register Session',name:'SHIFT'}}))
  assert.equal(await page.evaluate(()=>testBridge.prints.length),3,'Manual drawer opening also works without ERP')
  await page.evaluate(()=>test.printManager.reprint(test.printManager.state.jobs.find(job=>job.role==='receipt').key))
  assert.equal(api.length,0,'Offline reprint does not ask ERP for authorization')
  const saved=await page.evaluate(()=>test.printJournal.list())
  assert.ok(saved.every(row=>row.localAuthorization&&row.reportPending),'Local audit evidence is durable while ERP is absent')
  await page.reload({waitUntil:'domcontentloaded'});await page.waitForFunction(()=>window.ready,{}, {timeout:60000})
  await page.evaluate(()=>test.show());await page.waitForFunction(()=>!document.querySelector('.receipt-progress'))
  assert.equal(await page.evaluate(()=>testBridge.prints.length),0,'Reloading never automatically repeats an existing receipt or pulse')
  assert.equal(api.length,0)
  erp='hang'
  await page.evaluate(()=>{window.up=true;test.session.offline=false;test.receipt.name='ONLINE-SNAPSHOT';test.receipt.offline=false;test.receipt.idempotency_key='slow-server-sale';return test.show()})
  await page.waitForFunction(()=>testBridge.prints.length===1)
  await page.evaluate(()=>{const job=testBridge.jobs.at(-1);job.state='submitted';for(const socket of testBridge.sockets)if(socket.readyState===1)socket.message({event:'job.changed',data:job})})
  await page.waitForFunction(()=>testBridge.prints.length===2)
  assert.equal(await page.evaluate(()=>testBridge.prints.at(-1).format),'pdf','A hanging ERP audit cannot block receipt output')
  await page.evaluate(()=>{test.session.offline=true;window.up=false;test.cart.lines=[{item_code:'ITEM',item_name:'Cached item',qty:1,price:100,price_list_rate:100}];return test.cart.submit([{mode_of_payment:'Cash',amount:100}]).then(receipt=>window.queuedReceipt=receipt)})
  assert.ok(await page.evaluate(()=>queuedReceipt.offline&&queuedReceipt.idempotency_key&&queuedReceipt.name.endsWith(queuedReceipt.idempotency_key)))
  assert.equal(await page.evaluate(async()=>(await test.listQueue()).length),1,'Offline checkout is durably queued before returning its receipt')
  const started=Date.now()
  await page.evaluate(async()=>{
    window.up=true;test.session.offline=false
    test.cart.lines=[{item_code:'ITEM',item_name:'Cached item',qty:1,price:100,price_list_rate:100}]
    window.slowReceipt=await test.cart.submit([{mode_of_payment:'Cash',amount:100}])
  })
  assert.ok(Date.now()-started<6000,'A hanging server falls back to the durable sale queue promptly')
  assert.equal(await page.evaluate(()=>slowReceipt.offline&&test.session.offline),true)
  assert.equal(await page.evaluate(async()=>(await test.listQueue()).length),2)
  erp='busy'
  await page.evaluate(async()=>{
    window.up=true;test.session.offline=false
    test.cart.lines=[{item_code:'ITEM',item_name:'Cached item',qty:1,price:100,price_list_rate:100}]
    const receipt=await test.cart.submit([{mode_of_payment:'Cash',amount:100}])
    Object.assign(test.receipt,receipt)
    await test.show()
  })
  const afterBusySale=api.length
  await page.waitForFunction(()=>testBridge.prints.length===3)
  await page.evaluate(()=>{const job=testBridge.jobs.at(-1);job.state='submitted';for(const socket of testBridge.sockets)if(socket.readyState===1)socket.message({event:'job.changed',data:job})})
  await page.waitForFunction(()=>testBridge.prints.length===4)
  assert.equal(await page.evaluate(()=>testBridge.prints.at(-1).format),'pdf')
  assert.equal(api.length,afterBusySale,'HTTP 429 compute exhaustion cannot stop or add ERP dependencies to local receipt/drawer output')
  assert.equal(await page.evaluate(async()=>(await test.listQueue()).length),3)
  // A new completed sale with Off must leave paper to the explicit Print action.
  await page.evaluate(async()=>{
    test.setAutomaticReceipt('Till',false)
    const binding=await test.printManager.binding('Till');binding.drawer.enabled=false
    await test.printJournal.saveSetting('binding:Till',binding)
    Object.assign(test.receipt,{name:'MANUAL-ONLY',idempotency_key:'manual-only',offline:true})
    test.session.offline=true;window.up=false
    await test.show()
  })
  const manualButton=page.locator('[data-tour="receipt-print"]')
  await manualButton.waitFor();await page.waitForFunction(()=>!document.querySelector('[data-tour="receipt-print"]').disabled)
  assert.equal(await page.evaluate(()=>testBridge.prints.length),4,'Off does not print after the completed sale')
  await manualButton.click();await page.waitForFunction(()=>testBridge.prints.length===5)
  assert.equal(await page.evaluate(()=>testBridge.prints.at(-1).format),'pdf','Explicit manual Print receipt still works')
  const output=path.resolve(import.meta.dirname,'../docs/screenshots/offline-native')
  await mkdir(output,{recursive:true})
  await page.locator('.receipt-progress').waitFor({state:'detached'})
  await page.setViewportSize({width:1440,height:1000});await page.screenshot({path:path.join(output,'quiet-compute-stopped-desktop.png'),fullPage:true})
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(output,'quiet-compute-stopped-mobile.png'),fullPage:true})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  assert.deepEqual(errors,[])
  console.log('PASS actual SDK offline receipt/pulse/manual/reprint, local PDF/cached logo, zero ERP printing calls, reload dedupe, hanging ERP, HTTP 429 compute exhaustion and durable queued checkout')
} finally {await browser.close();await server.close()}
