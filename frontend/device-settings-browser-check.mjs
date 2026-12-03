// Real browser storage and Vue controls; API responses are isolated from live ERP.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url)), out = path.join(root, '../docs/screenshots/device-settings')
await mkdir(out, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0"><div id="app"></div><script type="module">
import {createApp,h,ref} from 'vue'; import {createPinia} from 'pinia';
import {useSessionStore} from '/src/stores/session.js'; import {useCartStore} from '/src/stores/cart.js';
import PrinterSettings from '/src/components/printing/PrinterSettings.vue';
import CustomerDisplayControls from '/src/components/CustomerDisplayControls.vue';
import * as device from '/src/deviceSettings.js'; import * as display from '/src/customerDisplay.js';
import * as content from '/src/displayContent.js'; import {printJournal} from '/src/printing/journal.js';
import {workstationId} from '/src/workstation.js'; import {kvGet,kvSet} from '/src/offline.js'; import '/src/styles.css';
const pinia=createPinia(), session=useSessionStore(pinia), cart=useCartStore(pinia);
session.user='manager@example.com';session.loaded=true;session.posProfile='Till A';session.availableProfiles=['Till A','Till B'];
session.permissions={settings:true};session.settings={enable_labels:false};
session.registerSession={name:'SHARED-SHIFT',status:'Open',opened_by:session.user};
if(window.cloneSeed){await printJournal.saveSetting('workstation',window.cloneSeed.print);await printJournal.saveSetting('binding:Till A',{profile:'Till A',receipt:'copied-printer'});await printJournal.saveSetting('approved',true);await printJournal.saveSetting('print-grants',['copied-printer']);localStorage.setItem('esafepos-shift-workstation',window.cloneSeed.shift)}
await device.initializeDeviceSettings();await device.restoreDeviceSettings('Till A');display.selectDisplayProfile('Till A');
const show=ref(false);createApp({render:()=>h('main',[h(PrinterSettings),h('button',{class:'btn btn-outline',onClick:()=>show.value=true},'Display controls'),show.value?h(CustomerDisplayControls,{onClose:()=>show.value=false}):null])}).use(pinia).mount('#app');
window.test={...device,...display,...content,printJournal,workstationId,kvGet,kvSet,session,cart};window.ready=true;
</script></body></html>`
const server = await createServer({root, base:'/', cacheDir:'node_modules/.vite-device-settings-check', server:{port:0,host:'127.0.0.1',hmr:false}, plugins:[{name:'device-check',configureServer(s){
  s.middlewares.use('/device-check.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/device-check.html',html))})
  s.middlewares.use('/reset.html',(req,res)=>{res.setHeader('Content-Type','text/html');res.end('<!doctype html><title>Reset test storage</title>')})
}}]})
await server.listen()
const browser = await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'})
const context = await browser.newContext({viewport:{width:1440,height:1000}})
const base = `http://127.0.0.1:${server.httpServer.address().port}`, errors=[], devices=new Map(), codes=new Map()
let offlineSave=false, manager=true, wrongDevice=null
await context.route('https://fonts.googleapis.com/**', r=>r.abort());await context.route('https://fonts.gstatic.com/**', r=>r.abort())
async function apiRoute(route){
  const method=route.request().url().split('/').pop(),args=route.request().postDataJSON() || {}
  let message={}
  if(method.startsWith('esafepos.api.device_settings.')){
    const action=method.split('.').pop()
    if(action==='save' && offlineSave){await route.abort('failed');return}
    if(action==='resolve'){
      if(!devices.has(args.device_token))devices.set(args.device_token,{device_id:crypto.randomUUID(),label:'POS device',workstation:[...devices.values()].some(d=>d.workstation===args.workstation)?crypto.randomUUID():args.workstation,print_workstation:[...devices.values()].some(d=>d.print_workstation===args.print_workstation)?crypto.randomUUID():args.print_workstation,prefs:{}})
      message=devices.get(args.device_token)
    }else if(action==='load'){const device=wrongDevice || devices.get(args.device_token);message={device_id:device.device_id,print_workstation:device.print_workstation,pos_profile:args.pos_profile,preferences:structuredClone(device.prefs[args.pos_profile] || {}),can_save_printers:manager}}
    else if(action==='save'){
      if(args.kind==='printers' && !manager){await route.fulfill({status:403,json:{exception:'PermissionError: Manager required'}});return}
      const device=devices.get(args.device_token);device.prefs[args.pos_profile] ||= {};device.prefs[args.pos_profile][args.kind]=args.value;message={ok:true}
    }else if(action==='recovery_code'){
      const device=devices.get(args.device_token);device.label=args.label;device.has_recovery_code=true
      const code=crypto.randomUUID();codes.set(code,args.device_token);message={...device,recovery_code:code}
    }else if(action==='recover'){
      const old=codes.get(args.code)
      if(!old){await route.fulfill({status:400,json:{exception:'ValidationError: Recovery code not found'}});return}
      const saved=devices.get(old);devices.delete(old);codes.delete(args.code);saved.has_recovery_code=false;saved.print_workstation=crypto.randomUUID();devices.set(args.device_token,saved);message=saved
    }
  }else if(method.endsWith('.receipt_workspace'))message={profiles:['Till A','Till B']}
  else if(method.endsWith('.get_printer_settings'))message={pos_profile:args.pos_profile,can_write:true,formats:[],invoice_doctype:'POS Invoice',esafe:{},host:'',port:9100}
  await route.fulfill({json:{message}})
}
await context.route('**/api/method/**',apiRoute)
let page
let secondContext, secondPage, secondId
async function open(){page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/device-check.html');await page.waitForFunction(()=>window.ready)}
async function wipe({cookies=false}={}){
  await page.close();const reset=await context.newPage();await reset.goto(base+'/reset.html')
  await reset.evaluate(async()=>{localStorage.clear();for(const name of ['esafepos','esafepos-printing'])await new Promise((resolve,reject)=>{const req=indexedDB.deleteDatabase(name);req.onsuccess=resolve;req.onerror=()=>reject(req.error);req.onblocked=()=>reject(new Error('Database remains open'))})})
  if(cookies)await context.clearCookies();await reset.close()
}
try{
  await open()
  const original=await page.evaluate(async()=>({shift:test.workstationId(),print:await test.printJournal.setting('workstation')}))
  await page.evaluate(async()=>{
    test.saveDisplayPresentation({defaultMode:'message',screen:'Customer screen',messageTitle:'Welcome back',messageBody:'Saved for this till',interval:15})
    await test.saveDevicePreference('Till A','printers',{receipt:'exact-receipt-id',labels:'exact-label-id',options:{receipt:{orientation:'portrait',duplex:'none',color:false}},receiptLayout:{80:{paperWidth:76,printableWidth:72,margins:{top:2,left:2,right:2,bottom:2},calibrated:true}}})
    await test.saveDevicePreference('Till B','display',{defaultMode:'closed',screen:'Other outlet screen'})
  })
  await page.waitForFunction(()=>!test.deviceSettingsState.pending)
  assert.equal(devices.size,1)
  secondContext=await browser.newContext({viewport:{width:1024,height:900}})
  await secondContext.route('https://fonts.googleapis.com/**',r=>r.abort());await secondContext.route('https://fonts.gstatic.com/**',r=>r.abort())
  await secondContext.route('**/api/method/**',apiRoute)
  await secondContext.addInitScript(seed=>{window.cloneSeed=seed},original)
  secondPage=await secondContext.newPage();secondPage.on('pageerror',e=>errors.push(e.message));await secondPage.goto(base+'/device-check.html');await secondPage.waitForFunction(()=>window.ready)
  assert.equal(await secondPage.evaluate(()=>test.session.user),await page.evaluate(()=>test.session.user))
  assert.equal(await secondPage.evaluate(()=>test.session.registerSession.name),await page.evaluate(()=>test.session.registerSession.name))
  secondId=await secondPage.evaluate(async()=>({shift:test.workstationId(),print:await test.printJournal.setting('workstation')}))
  assert.notEqual(secondId.print,original.print);assert.notEqual(secondId.shift,original.shift)
  assert.equal(await secondPage.evaluate(()=>test.printJournal.setting('binding:Till A')),null,'Copied local printers must not become another device default')
  assert.equal(await secondPage.evaluate(()=>test.printJournal.setting('approved')),false)
  await secondPage.evaluate(()=>test.saveDevicePreference('Till A','printers',{receipt:'second-device-printer',labels:'second-device-label'}))
  await secondPage.evaluate(()=>test.saveDevicePreference('Till A','display',{defaultMode:'closed',screen:'Second-device monitor'}))
  await Promise.all([page.evaluate(()=>test.restoreDeviceSettings('Till A')),secondPage.evaluate(()=>test.restoreDeviceSettings('Till A'))])
  assert.equal(await page.evaluate(async()=>(await test.printJournal.setting('binding:Till A')).receipt),'exact-receipt-id')
  assert.equal(await secondPage.evaluate(async()=>(await test.printJournal.setting('binding:Till A')).receipt),'second-device-printer')
  assert.equal(await secondPage.evaluate(()=>test.loadPresentation('Till A').screen),'Second-device monitor')
  wrongDevice=[...devices.values()].find(d=>d.print_workstation===secondId.print)
  await page.evaluate(()=>test.restoreDeviceSettings('Till A'))
  assert.match(await page.evaluate(()=>test.deviceSettingsState.error),/another device/)
  assert.equal(await page.evaluate(async()=>(await test.printJournal.setting('binding:Till A')).receipt),'exact-receipt-id')
  wrongDevice=null
  console.log('PASS same user/outlet/shift on two devices keeps distinct printers/displays; copied IDs and foreign restore responses are rejected')
  await wipe();await open()
  assert.equal(devices.size,2,'The surviving cookie must rediscover its own device after local storage and IndexedDB are cleared')
  assert.deepEqual(await page.evaluate(async()=>({shift:test.workstationId(),print:await test.printJournal.setting('workstation')})),original)
  assert.equal(await page.evaluate(()=>test.displayPresentation.value.messageTitle),'Welcome back')
  assert.equal(await page.evaluate(async()=>(await test.printJournal.setting('binding:Till A')).receipt),'exact-receipt-id')
  assert.equal(await page.evaluate(()=>test.displayPresentation.value.screen),'Customer screen')
  assert.equal(await page.evaluate(()=>test.printJournal.setting('approved')),undefined,'No native approval is restored')
  console.log('PASS cookie recognition restores display, exact queues, calibration and workstation IDs after cache/database loss; grants stay local')
  // IndexedDB recognizes the same device even if cookies and localStorage are lost.
  await page.evaluate(()=>{localStorage.clear();document.cookie='esafepos-device-identity=; Path=/; Max-Age=0'})
  await page.reload();await page.waitForFunction(()=>window.ready);assert.equal(devices.size,2)
  console.log('PASS IndexedDB fallback survives cookie/localStorage loss')
  offlineSave=true
  await page.evaluate(()=>test.saveDevicePreference('Till A','display',{defaultMode:'message',messageTitle:'Offline edit',interval:15}))
  assert.equal(await page.evaluate(()=>test.deviceSettingsState.pending),true)
  await page.evaluate(()=>test.restoreDeviceSettings('Till A'))
  assert.equal(await page.evaluate(()=>test.loadPresentation('Till A').messageTitle),'Offline edit','The older server copy must not overwrite an unsynced edit')
  offlineSave=false
  await page.evaluate(()=>test.restoreDeviceSettings('Till A'))
  assert.equal(await page.evaluate(()=>test.deviceSettingsState.pending),false)
  await page.evaluate(()=>test.restoreDeviceSettings('Till B'))
  assert.equal(await page.evaluate(()=>test.loadPresentation('Till B').screen),'Other outlet screen')
  assert.equal(await page.evaluate(()=>test.loadPresentation('Till A').messageTitle),'Offline edit')
  console.log('PASS offline edits retry without being overwritten; outlets retain separate defaults')
  manager=false
  await page.evaluate(()=>test.saveDevicePreference('Till A','printers',{receipt:'pending-manager-queue'}))
  await page.evaluate(()=>test.saveDevicePreference('Till A','display',{defaultMode:'message',messageTitle:'Offline edit',interval:15}))
  assert.equal([...devices.values()][0].prefs['Till A'].display.messageTitle,'Offline edit')
  assert.equal([...devices.values()][0].prefs['Till A'].printers.receipt,'exact-receipt-id','A cashier cannot upload pending manager-only printer changes')
  assert.equal(await page.evaluate(()=>test.deviceSettingsState.pending),true)
  manager=true
  await page.evaluate(()=>test.saveDevicePreference('Till A','printers',{receipt:'exact-receipt-id'}))
  assert.equal(await page.evaluate(()=>test.deviceSettingsState.pending),false)
  console.log('PASS pending manager-only printer edits cannot block cashier display backup')
  await page.getByText('Device name and recovery',{exact:true}).click()
  await page.getByLabel('Device name',{exact:true}).fill('Front counter computer')
  await page.getByRole('button',{name:'Generate recovery code',exact:true}).click()
  await page.locator('.device-code code').waitFor()
  const recovery=await page.locator('.device-code code').textContent()
  for(const width of [1440,390]){
    await page.setViewportSize({width,height:1000})
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
    await page.screenshot({path:path.join(out,`printers-${width}.png`)})
  }
  await page.getByRole('button',{name:'Display controls',exact:true}).click();await page.locator('dialog').waitFor()
  await page.locator('dialog').getByText('Device name and recovery',{exact:true}).click()
  for(const width of [1440,390]){
    await page.setViewportSize({width,height:1000})
    assert.equal(await page.locator('dialog').evaluate(el=>el.scrollWidth<=el.clientWidth),true)
    await page.locator('dialog .device-settings').scrollIntoViewIfNeeded()
    await page.screenshot({path:path.join(out,`display-${width}.png`)})
  }
  await wipe({cookies:true});await open()
  assert.equal(await page.evaluate(()=>test.displayPresentation.value.messageTitle),'','A new browser must not guess another device by hardware/IP')
  await page.getByText('Device name and recovery',{exact:true}).click()
  await page.getByLabel('Saved recovery code',{exact:true}).fill(recovery)
  await page.getByRole('button',{name:'Restore saved device',exact:true}).click()
  await page.getByText('Device restored. Generate a new recovery code, approve this device’s printers and configure its cash drawer.',{exact:true}).waitFor()
  assert.equal(await page.evaluate(()=>test.displayPresentation.value.messageTitle),'Offline edit')
  assert.equal(await page.evaluate(async()=>(await test.printJournal.setting('binding:Till A')).receipt),'exact-receipt-id')
  assert.equal(await page.evaluate(()=>test.workstationId()),original.shift)
  assert.notEqual(await page.evaluate(()=>test.printJournal.setting('workstation')),original.print,'Recovery requires a new local drawer setup')
  assert.equal(await secondPage.evaluate(async()=>(await test.printJournal.setting('binding:Till A')).receipt),'second-device-printer','Recovering one device never changes the other device')
  assert.equal(await page.evaluate(()=>test.printJournal.setting('approved')),false)
  assert.deepEqual(await page.evaluate(()=>test.printJournal.setting('print-grants')),[])
  await page.evaluate(async code=>{try{await test.recoverDeviceSettings(code,'Till A');throw new Error('Code was reused')}catch(e){if(!e.message.includes('Recovery code not found'))throw e}},recovery)
  await page.evaluate(()=>test.session.permissions.settings=false)
  assert.equal(await page.getByText('Device name and recovery',{exact:true}).count(),0)
  assert.deepEqual(errors,[])
  console.log('PASS manager recovery after complete data loss consumes code, restores identity/defaults, preserves native approval requirements and hides recovery from cashiers')
  console.log('PASS desktop/mobile printer and customer-display layouts; screenshots saved')
}catch(error){console.error(error);throw error}
finally{await browser.close();await Promise.race([server.close(),new Promise(resolve=>setTimeout(resolve,3000))])}
