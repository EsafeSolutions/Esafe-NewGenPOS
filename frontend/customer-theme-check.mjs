import assert from 'node:assert/strict'
import { createServer } from 'vite'
const {chromium} = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import{createApp,h}from'vue';import{createPinia}from'pinia';import Display from'/src/views/CustomerDisplayView.vue';import{publishCart,onDisplayRequest,displayTerminalId}from'/src/customerDisplay';import{setTheme}from'/src/theme';import'/src/styles.css';import'/src/motion.css';
const snapshot={company:'Theme fixture',items:[{code:'ITEM',name:'Rice',qty:2,rate:'480.00',amount:'960.00'}],total:'960.00',count:1,presentation:{mode:'live'}};
window.fixture={setTheme,displayTerminalId,publish:()=>publishCart(snapshot)};onDisplayRequest(window.fixture.publish);createApp({render:()=>location.hash.startsWith('#/display')?h(Display):h('p','Theme publisher')}).use(createPinia()).mount('#app');window.ready=true;
</script></body></html>`
const server = await createServer({cacheDir:'node_modules/.vite-customer-theme-check',base:'/',server:{host:'127.0.0.1',port:0},plugins:[{name:'theme-fixture',configureServer(s){s.middlewares.use('/theme-check',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/theme-check',html))})}}]})
await server.listen()
const browser = await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
try {
  const context = await browser.newContext(), till = await context.newPage(), errors=[]
  await context.route('https://fonts.googleapis.com/**',r=>r.abort())
  const url='http://127.0.0.1:'+server.httpServer.address().port+'/theme-check'
  await till.goto(url);await till.waitForFunction(()=>window.ready)
  const terminal = await till.evaluate(()=>window.fixture.displayTerminalId), display = await context.newPage()
  display.on('pageerror',e=>errors.push(e.message))
  await display.goto(url+'#/display?terminal='+terminal);await display.waitForFunction(()=>window.ready)
  for (const value of ['light','lime','blue','white','dark']) {
    await till.evaluate(value=>{window.fixture.setTheme(value);window.fixture.publish()},value)
    await display.waitForFunction(value=>document.documentElement.dataset.theme===value,value)
    await display.locator('.cd-latest').getByText('Rice',{exact:true}).waitFor()
    const ratio = await display.locator('.cd-latest').evaluate(el=>{
      const style=getComputedStyle(el),rgb=v=>v.match(/[\d.]+/g).slice(0,3).map(Number)
      const luminance=c=>c.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0)
      const a=luminance(rgb(style.color)),b=luminance(rgb(style.backgroundColor));return(Math.max(a,b)+.05)/(Math.min(a,b)+.05)
    })
    assert.ok(ratio>=4.5,value+' customer display contrast '+ratio)
  }
  assert.deepEqual(errors,[])
  console.log('PASS paired customer display follows all five themes with readable primary panels')
} finally { await browser.close();await server.close() }
