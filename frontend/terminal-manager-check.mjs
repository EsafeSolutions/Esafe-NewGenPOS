import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { mkdir } from 'node:fs/promises'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import {createApp} from 'vue';import {createPinia} from 'pinia';import {createRouter,createMemoryHistory} from 'vue-router';import App from '/src/App.vue';import {initializeDeviceSettings} from '/src/deviceSettings.js';import {startTerminalHealth} from '/src/terminalHealth.js';import TerminalManager from '/src/views/TerminalManagerView.vue';import {useSessionStore} from '/src/stores/session.js';import {useCartStore} from '/src/stores/cart.js';import {useCatalogStore} from '/src/stores/catalog.js';import {useHelpStore} from '/src/stores/help.js';import {printManager} from '/src/printing/index.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);session.loaded=true;session.user='admin';session.posProfile='Till A';session.availableProfiles=['Till A','Till B'];session.company='Esafe Store';session.permissions={settings:true,is_manager:true};session.settings={till_languages:['en'],enable_till_lock:0};session.bootstrap=async()=>{};session.watchConnection=()=>{};window.notices=[];session.notify=message=>notices.push(message);const catalog=useCatalogStore(pinia);for(const key of ['fetch','cacheFullCatalog','cacheCustomers'])catalog[key]=async()=>{};useHelpStore(pinia).init=()=>{};printManager.resume=async()=>{};printManager.state.connection='connected';await initializeDeviceSettings();const router=createRouter({history:createMemoryHistory(),routes:[{path:'/terminals',component:TerminalManager}]});await router.push('/terminals');await router.isReady();createApp(App).use(pinia).use(router).mount('#app');window.test={session,printManager,startTerminalHealth};window.ready=true;
</script></body></html>`
let queued=[];const commandRequests=[];const server=await createServer({root:import.meta.dirname,base:'/',server:{host:'127.0.0.1',port:0,hmr:false},plugins:[{name:'terminal-fixture',configureServer(s){s.middlewares.use('/terminal-test.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/terminal-test.html',html))})}}]})
await server.listen();const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'}),page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],calls=[]
page.on('pageerror',e=>errors.push(e.message))
await page.route('https://fonts.googleapis.com/**',r=>r.abort());await page.route('https://fonts.gstatic.com/**',r=>r.abort())
await page.route('**/api/method/**',r=>{const method=r.request().url().split('/').at(-1);calls.push(method);let message={};if(method.endsWith('.resolve'))message={device_id:'device1',label:'Main counter',workstation:'12345678-1234-4123-8123-123456789012',print_workstation:'12345678-1234-4123-8123-123456789013'};if(method.endsWith('list_terminals'))message={terminals:[{device_id:'device1',label:'Main counter',commands:queued,health:{seen_at:new Date().toISOString(),printer:'connected',queued:0,refused:0,user:'cashier1',version:'8.0.5',remote_protocol:1,printers:[{id:'approved',name:'Approved receipt',approved:true},{id:'unapproved',name:'Not approved',approved:false}]}},{device_id:'device2',label:'Second counter',health:{seen_at:'2026-01-01T00:00:00Z',printer:'disconnected',queued:3,refused:1,user:'cashier2',version:'8.0.2'}}],next_start:null};if(method.endsWith('server_status'))message={available:true,checked_at:new Date().toISOString(),database_ms:4,database_bytes:200000000,load_average:[0.2,0.3,0.4],memory:{percent:30,process_rss:50000000},process_cpu_seconds:6,frappe_version:'15-fixture',cloud_quota:null};if(method.endsWith('request_command')){const data=r.request().postDataJSON();commandRequests.push(data);queued.push({id:data.request_id,action:data.action,status:'queued',requested_by:'admin',created_at:new Date().toISOString()});message={ok:true,command_id:data.request_id}};if(method.endsWith('cancel_command')){queued[0].status='cancelled';message={ok:true}};if(method.endsWith('ping'))message={ok:true,user:'admin'};return r.fulfill({json:{message}})})
try {
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port+'/terminal-test.html')
  await page.getByText('Recently reported',{exact:true}).waitFor();await page.getByText('Status outdated',{exact:true}).waitFor()
  await page.waitForFunction(()=>window.ready)
  await page.evaluate(async()=>{const stop=test.startTerminalHealth(test.session,test.printManager);await new Promise(resolve=>setTimeout(resolve,200));stop()})
  assert.equal(calls.filter(x=>x.endsWith('report_health')).length,1,'Duplicate reporters share one device report budget')
  assert.equal(await page.getByRole('link',{name:'Terminal Manager',exact:true}).count(),1)
  await page.getByLabel('Terminal name').first().fill('Front counter');await page.getByRole('button',{name:'Save name',exact:true}).first().click()
  await page.waitForFunction(()=>!document.querySelector('.terminal-manager button').disabled)
  assert.ok(calls.some(x=>x.endsWith('rename_terminal')))
  await page.getByRole('button',{name:'Manage terminal',exact:true}).first().click()
  await page.getByRole('button',{name:'Restart POS',exact:true}).click()
  await page.getByRole('button',{name:'Send remote command',exact:true}).click()
  await page.getByText('Command queued. Refresh to review its acknowledgement.',{exact:true}).waitFor()
  assert.equal(commandRequests[0].action,'restart_pos')
  await page.getByRole('button',{name:'Cancel queued command',exact:true}).click()
  await page.locator('.command-history li').filter({hasText:'cancelled'}).waitFor()
  await page.getByLabel('Printer assignment: receipt',{exact:true}).selectOption('approved')
  assert.equal(await page.getByLabel('Printer assignment: receipt',{exact:true}).locator('option[value="unapproved"]').count(),0)
  await page.getByRole('button',{name:'Review printer changes',exact:true}).click()
  await page.getByRole('button',{name:'Send remote command',exact:true}).click()
  await page.getByText('Command queued. Refresh to review its acknowledgement.',{exact:true}).waitFor()
  assert.equal(commandRequests[1].action,'configure_printers')
  assert.equal(commandRequests[1].configuration.receipt,'approved')
  assert.equal(await page.getByText('Host memory used',{exact:true}).count(),1)
  await mkdir('../docs/screenshots/terminals',{recursive:true});await page.screenshot({path:'../docs/screenshots/terminals/remote-admin-desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await page.screenshot({path:'../docs/screenshots/terminals/remote-admin-mobile.png',fullPage:true})
  const count=calls.filter(x=>x.endsWith('list_terminals')).length
  await page.evaluate(()=>{test.session.permissions={settings:false,is_manager:false};test.session.offline=true;Object.defineProperty(navigator,'onLine',{configurable:true,get:()=>false});test.session.remindInternet();test.session.remindInternet()})
  await page.getByText('Only a POS settings administrator can open Terminal Manager.',{exact:true}).waitFor()
  assert.equal(await page.locator('.connection-menu').count(),0,'Cashiers have no connection or sync menu')
  assert.equal(await page.getByRole('link',{name:'Terminal Manager',exact:true}).count(),0)
  assert.equal(await page.evaluate(()=>notices.length),0,'Cashiers receive no internet reminder')
  assert.equal(calls.filter(x=>x.endsWith('list_terminals')).length,count)
  assert.deepEqual(errors,[])
  console.log('PASS admin terminal list/rename/stale reports, responsive UI, cashier diagnostics/reminder isolation')
} finally {await browser.close();await server.close()}
