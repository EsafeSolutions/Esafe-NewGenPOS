// Actual API/session behavior with controlled HTTP responses; no live ERP writes.
import assert from 'node:assert/strict'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const html = `<!doctype html><div id="app"></div><script type="module">
import {createPinia} from 'pinia'; import {useSessionStore} from '/src/stores/session.js';
import {call,OfflineError,serverConnection,serverRetryDelay} from '/src/api.js';
window.test={session:useSessionStore(createPinia()),call,OfflineError,serverConnection,serverRetryDelay};
</script>`
const server = await createServer({root:import.meta.dirname,base:'/',cacheDir:'node_modules/.vite-network-recovery',server:{host:'127.0.0.1',port:0,hmr:false},plugins:[{
  name:'recovery-test',configureServer(s){s.middlewares.use('/recovery.html',async(req,res)=>{
    res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/recovery.html',html))
  })},
}]})
await server.listen()
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true})
const page = await browser.newPage()
const errors=[];page.on('pageerror',error=>errors.push(error.message))
let mode='ok',calls=0
await page.route('**/api/method/**',async route=>{
  calls++
  if(mode==='timeout') return // Leave pending until the actual API deadline aborts it.
  if(mode==='down') return route.abort()
  if(mode==='csrf') return route.fulfill({status:403,json:{exc_type:'CSRFTokenError'}})
  if(mode==='busy') return route.fulfill({status:429,headers:{'Retry-After':'2'},json:{}})
  return route.fulfill({json:{message:{ok:true,user:mode==='guest'?'Guest':'cashier'}}})
})
await page.route('**/pos',route=>{if(mode==='csrf')return;return route.fulfill({contentType:'text/html',body:'<script>csrf_token="fresh"</script>'})})
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/recovery.html`)
  await page.waitForFunction(()=>window.test)
  for(const [response,reason] of [['timeout','slow'],['csrf','slow'],['down','unreachable'],['busy','busy']]) {
    mode=response
    assert.equal(await page.evaluate(async()=>{
      try {await test.call('fixture',{}, {timeout:80,progress:false})}
      catch(error){return error instanceof test.OfflineError && error.reason}
    }),reason)
  }
  const blocked=calls
  assert.equal(await page.evaluate(async()=>{try{await test.call('fixture')}catch(error){return error.reason}}),'busy')
  assert.equal(calls,blocked,'429 pauses all callers instead of hammering the server')
  const delay=await page.evaluate(()=>test.serverRetryDelay())
  assert.ok(delay>0 && delay<=2000,'Honor short Retry-After without imposing a minute')
  await page.waitForTimeout(delay+30);mode='ok'
  await page.evaluate(()=>test.call('fixture'))
  assert.equal(await page.evaluate(()=>test.serverConnection.reason),'')
  assert.deepEqual(await page.evaluate(async()=>{
    const session=test.session,original=window.setTimeout,clear=window.clearTimeout,delays=[],callbacks=[]
    session.offline=true;session.notify=()=>{}
    const reconnect=session.reconnect
    let active=0,maxActive=0
    session.reconnect=async()=>{active++;maxActive=Math.max(maxActive,active);await Promise.resolve();active--}
    window.setTimeout=(fn,ms)=>{delays.push(ms);callbacks.push(fn);return callbacks.length}
    window.clearTimeout=()=>{}
    try {session.startHeartbeat();session.startHeartbeat();for(let i=0;i<5;i++)await callbacks[i]();session.offline=false;await callbacks[5]();session.stopHeartbeat()}
    finally {window.setTimeout=original;window.clearTimeout=clear;session.reconnect=reconnect}
    return {delays,maxActive}
  }),{delays:[2000,5000,10000,30000,60000,60000],maxActive:1})
  assert.equal(await page.evaluate(async()=>{
    const session=test.session,original=window.setTimeout,clear=window.clearTimeout,reconnect=session.reconnect,callbacks=[]
    window.setTimeout=fn=>{callbacks.push(fn);return callbacks.length};window.clearTimeout=()=>{}
    session.offline=true
    session.reconnect=async()=>{session.stopHeartbeat();session.startHeartbeat()}
    try {session.startHeartbeat();await callbacks[0]();return callbacks.length}
    finally {session.stopHeartbeat();window.setTimeout=original;window.clearTimeout=clear;session.reconnect=reconnect}
  }),2,'A stopped in-flight probe cannot start another retry loop')
  mode='ok'
  const before=calls
  assert.deepEqual(await page.evaluate(async()=>{
    const session=test.session;session.user='cashier';session.offline=true
    let boots=0,flushes=0
    session.bootstrap=async()=>{boots++;session.offline=false}
    session.flushQueue=async()=>{flushes++};session.refreshStockAfterOutage=()=>{}
    await Promise.all([session.reconnect(),session.reconnect(),session.reconnect()])
    return {boots,flushes,offline:session.offline}
  }),{boots:1,flushes:1,offline:false})
  assert.equal(calls-before,1,'Recovery shares one authenticated ping and bootstrap')
  mode='guest'
  assert.equal(await page.evaluate(async()=>{test.session.offline=true;await test.session.reconnect();return test.session.offline}),true,'Guest ping cannot restore a cashier session')
  assert.deepEqual(await page.evaluate(async()=>{
    const {createEsafeService}=await import('/src/printing/esafe.js')
    const settings=new Map([['approved',true]]),events=new Map()
    let attempts=0,prints=0
    const client={isConnected:true,isPaired:true,printers:{list:async()=>[],getDefault:async()=>null},jobs:{list:async()=>[]},
      connect:async()=>{attempts++;if(attempts<=3)throw Error('Manager stopped');client.isConnected=true;return {paired:true,port:17651}},
      disconnect:()=>{client.isConnected=false},print:async()=>{prints++},
      on:(name,fn)=>{events.set(name,fn);return()=>events.delete(name)}}
    const journal={setting:async key=>settings.get(key),list:async()=>[]}
    const service=createEsafeService({client,journal,wait:async()=>{}})
    await service.resume();client.isConnected=false;events.get('connection.closed')()
    const tick=()=>new Promise(resolve=>setTimeout(resolve,0))
    for(let i=0;i<30&&attempts<3;i++)await tick()
    await tick();const burst=attempts
    window.dispatchEvent(new Event('focus'))
    for(let i=0;i<30&&service.state.connection!=='connected';i++)await tick()
    const recovered=service.state.connection
    service.dispose();window.dispatchEvent(new Event('focus'));await tick()
    return {burst,attempts,prints,recovered,listeners:events.size}
  }),{burst:3,attempts:4,prints:0,recovered:'connected',listeners:0})
  assert.deepEqual(errors,[])
  console.log('PASS timeout/network/throttle classification, Retry-After, adaptive shared recovery, identity and manager focus recovery without replay')
} finally {await browser.close();await server.close()}
