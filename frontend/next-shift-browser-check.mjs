// Real opening/release UI, simulated server and saved shift. No live posting.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const root=path.dirname(fileURLToPath(import.meta.url)),out=path.resolve(root,'../docs/screenshots/next-shift')
await mkdir(out,{recursive:true})
const html=`<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import{createApp,h}from'vue';import{createPinia}from'pinia';import{createRouter,createMemoryHistory}from'vue-router';import OpenRegisterOverlay from'/src/components/OpenRegisterOverlay.vue';import{useSessionStore}from'/src/stores/session.js';import'/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),cashier=location.search.includes('cashier');session.user='fixture';session.posProfile='Stores';session.currency='LKR';session.settings={};session.paymentModes=[];session.permissions={is_manager:!cashier,open_register:true,close_register:true};session.pendingClosing={session:'OLD',closing_status:'Failed',closing_error:'Item 00102 is disabled',closing_attempts:30,new_shift_blocked:true,force_shift_released:false};session.notify=()=>{};window.openings=[];window.session=session;window.released=false;
session.bootstrap=async()=>{session.pendingClosing={...session.pendingClosing,new_shift_blocked:!window.released,force_shift_released:window.released}};session.openRegister=async(amount)=>{window.openings.push(amount);session.registerSession={name:'NEW',opening_float:amount}};
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}},{path:'/register',component:{render:()=>null}}]});await router.push('/');await router.isReady();createApp({render:()=>h('main',{style:'position:relative;min-height:100vh'},session.registerOpen?h('h1','New shift ready — sell'):h(OpenRegisterOverlay))}).use(pinia).use(router).mount('#app');
</script></body></html>`
const server=await createServer({root,base:'/',server:{host:'127.0.0.1',port:0,open:false},plugins:[{name:'next-shift',configureServer(s){s.middlewares.use('/next-shift.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/next-shift.html',html))})}}]})
await server.listen()
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],calls=[]
let released=false
page.on('pageerror',e=>errors.push(e.message))
page.on('dialog',dialog=>dialog.accept())
await page.route('https://fonts.googleapis.com/**',route=>route.abort())
await page.route('https://fonts.gstatic.com/**',route=>route.abort())
await page.route('**/api/method/**',async route=>{
  const method=route.request().url().split('.').pop(),args=route.request().postDataJSON();calls.push(method)
  let message
  if(method==='closing_entry_status')message={status:'Closing',closing_status:'Failed',closing_error:'Item 00102 is disabled',closing_attempts:30,new_shift_blocked:!released,force_shift_released:released}
  else if(method==='force_close_shift'){assert.equal(args.session,'OLD');assert.ok(args.reason.trim());released=true;await page.evaluate(()=>{window.released=true});message={released:true}}
  else if(method==='closing_issues')message={issues:[],saved_errors:['Item 00102 is disabled']}
  else throw new Error('Unexpected API '+method)
  await route.fulfill({json:{message}})
})
try{
  const url=`http://127.0.0.1:${server.httpServer.address().port}/next-shift.html`
  await page.goto(url,{waitUntil:'domcontentloaded'})
  await page.getByText('Previous shift saved — posting pending',{exact:true}).waitFor()
  assert.equal(await page.getByText('Item 00102 is disabled',{exact:true}).count(),0,'technical details are not loaded or shown by default')
  assert.equal(calls.includes('closing_issues'),false)
  await page.getByRole('button',{name:'Continue with a new shift',exact:true}).click()
  const reason=page.getByRole('textbox',{name:'Reason for allowing the next shift'})
  await reason.fill('')
  assert.equal(await page.getByRole('button',{name:'Allow next shift',exact:true}).isDisabled(),true)
  await reason.fill('Continue trading while accounts fixes the prior posting')
  await page.screenshot({path:path.join(out,'manager-desktop.png'),fullPage:true})
  await page.setViewportSize({width:390,height:844})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  await page.screenshot({path:path.join(out,'manager-mobile.png'),fullPage:true})
  await page.getByRole('button',{name:'Allow next shift',exact:true}).click()
  await page.getByRole('button',{name:'Open a new shift',exact:false}).waitFor()
  assert.equal(await page.evaluate(()=>window.session.pendingClosing.closing_error),'Item 00102 is disabled','posting failure is retained for manager follow-up')
  await page.getByRole('button',{name:'Open a new shift',exact:false}).click()
  await page.getByRole('heading',{name:'New shift ready — sell'}).waitFor()
  assert.deepEqual(await page.evaluate(()=>window.openings),[0])
  released=false
  await page.goto(url+'?cashier',{waitUntil:'domcontentloaded'})
  await page.getByText('Ask your manager to allow the next shift.',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'Continue with a new shift'}).count(),0)
  assert.equal(await page.getByText('Item 00102 is disabled',{exact:true}).count(),0)
  assert.equal(await page.getByText('Manager posting details and repairs',{exact:true}).count(),0)
  await page.screenshot({path:path.join(out,'cashier-mobile.png'),fullPage:true})
  assert.deepEqual(errors,[])
  console.log('Next-shift checks passed: manager release, reason gate, fresh opening, retained errors, quiet cashier view and desktop/mobile.')
}catch(error){console.error(error);process.exitCode=1}finally{await browser.close();await server.close()}
