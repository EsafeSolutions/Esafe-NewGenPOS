// Real payment component, current stores, synthetic tenders only.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module">
import{createApp,h,ref,nextTick}from'vue';import{createPinia}from'pinia';import PaymentOverlay from'/src/components/PaymentOverlay.vue';import{useSessionStore}from'/src/stores/session.js';import{useCartStore}from'/src/stores/cart.js';import'/src/styles.css';import'/src/motion.css';import{glide,magnetic}from'/src/motion';
const pinia=createPinia(),session=useSessionStore(pinia),cart=useCartStore(pinia),visible=ref(false);window.submissions=[];session.user='fixture';session.posProfile='Till';session.company='Esafe Grocery';session.currency='LKR';session.defaultCustomer='Walk-in';session.registerSession={name:'REG-TEST'};session.permissions={sell:true};session.settings={enable_customer_display:1};session.offline=true;session.notify=()=>{};
cart.quote=async()=>({payable:4480,blocked_modes:window.blocked||{}});cart.submit=async(payments)=>{window.submissions.push(payments);if(window.defer)await new Promise((resolve,reject)=>window.settle={resolve,reject});return{name:'SYNTHETIC',grand_total:4480}};
createApp({render:()=>visible.value?h(PaymentOverlay,{onClose:()=>visible.value=false,onDone:()=>visible.value=false}):h('p','Sale workspace')}).use(pinia).directive('glide',glide).directive('magnetic',magnetic).mount('#app');
window.reset=async({many=false,reference=false,offline=true}={})=>{visible.value=false;await nextTick();cart.clear();session.offline=offline;session.permissions.sell=true;cart.lines=[{item_code:'TEST',item_name:'Synthetic item',price:4480,qty:1}];session.paymentModes=[{mode_of_payment:'Cash',type:'Cash',default:1},{mode_of_payment:'Credit Card',type:'Bank',require_reference:reference,reference_label:reference?'Terminal reference':''},{mode_of_payment:'Bank Draft',type:'Bank'},...(many?Array.from({length:8},(_,i)=>({mode_of_payment:'Other tender '+(i+1),type:'Bank'})):[])];visible.value=true;await nextTick();};await window.reset();window.fixture={session,cart};window.ready=true;
</script></body></html>`
const server = await createServer({ base:'/', server:{host:'127.0.0.1',port:0}, plugins:[{name:'payment-layout',configureServer(s){s.middlewares.use('/payment-layout.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/payment-layout.html',html))})}}] })
await server.listen()
const browser = await chromium.launch({ headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe' })
try {
  const page = await browser.newPage(), errors=[]
  page.on('pageerror',error=>{errors.push(error.message);console.error(error.message)})
  await page.route('https://fonts.googleapis.com/**',r=>r.abort())
  await page.route('**/api/method/**',r=>r.fulfill({json:{message:{}}}))
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/payment-layout.html`,{waitUntil:'domcontentloaded'})
  await page.waitForFunction(()=>window.ready)
  const out='../docs/screenshots/payment-fit';await mkdir(out,{recursive:true})
  async function fits(label) {
    const measure=await page.locator('.pay-overlay').evaluate(el=>{const body=el.querySelector('.pay-body'),button=el.querySelector('.complete'),box=el.getBoundingClientRect(),b=button.getBoundingClientRect();return {scroll:body.scrollHeight-body.clientHeight,dialog:el.scrollHeight-el.clientHeight,x:box.x,right:box.right,bottom:b.bottom,height:innerHeight,width:innerWidth,parts:[...body.querySelectorAll('.payment-tools,.amount-due,.tender,.tender-label,.tender-input,.tender-actions,.cash-counter,.cash-denominations,.payment-review')].map(node=>[node.className,node.getBoundingClientRect().height,getComputedStyle(node).minHeight])}})
    if(measure.scroll>1)await page.screenshot({path:`${out}/failure.png`})
    assert.ok(measure.scroll<=1,`${label}: payment body needs ${measure.scroll}px scroll ${JSON.stringify(measure)}`)
    assert.ok(measure.dialog<=1&&measure.x>=0&&measure.right<=measure.width+1&&measure.bottom<=measure.height,`${label}: completion stays on screen`)
  }
  for(const [width,height]of[[1440,900],[1024,600],[800,480],[640,480],[390,844],[360,640],[320,568],[320,480],[667,375]]){
    await page.setViewportSize({width,height});await page.evaluate(()=>window.reset({reference:true}));await page.locator('.tender-input').waitFor();await page.waitForFunction(()=>!document.querySelector('.pay-body[inert]'))
    await fits(`${width}x${height}`);await page.screenshot({path:`${out}/payment-${width}x${height}.png`})
    await page.keyboard.press('F6');await page.locator('.cash-denominations').waitFor();await fits(`count cash ${width}x${height}`)
    await page.keyboard.press('Alt+a');assert.equal(await page.locator('.tender-input').inputValue(),'5000')
    await page.keyboard.press('Alt+Backspace');assert.equal(await page.locator('.tender-input').inputValue(),'0')
    await page.keyboard.press('F6');await page.locator('.cash-counter').waitFor({state:'detached'})
    await page.locator('.tender-input').fill('1000');await page.keyboard.press('Alt+2');await page.locator('.reference-needed').waitFor();assert.equal(await page.getByRole('progressbar',{name:'Payment allocated'}).getAttribute('aria-valuenow'),'22');await fits('reference '+width+'x'+height)
    await page.keyboard.press('F9');assert.equal(await page.locator('.split-ref').evaluate(el=>el===document.activeElement),true)
    await page.locator('.split-ref').fill('TERM-'+width)
    console.log(`PASS payment, cash counter and required reference fit ${width}x${height}`)

  }
  await page.setViewportSize({width:800,height:480});await page.evaluate(()=>window.reset({many:true,reference:true}));await page.waitForFunction(()=>!document.querySelector('.pay-body[inert]'))
  await page.keyboard.press('Alt+ArrowRight');assert.ok((await page.locator('.methods').innerText()).includes('Other tender'));await page.keyboard.press('Alt+ArrowLeft')
  await page.keyboard.press('F2');assert.equal(await page.locator('.tender-input').evaluate(el=>el===document.activeElement),true)
  await page.locator('.tender-input').fill('2000');await page.keyboard.press('Alt+1')
  await page.locator('.tender-input').fill('1000');await page.keyboard.press('Alt+2')
  await page.locator('.split-ref').waitFor();await fits('required card reference')
  assert.equal(await page.locator('.complete').isDisabled(),true)
  await page.keyboard.press('F10');assert.equal(await page.evaluate(()=>submissions.length),0)
  await page.locator('.split-ref').fill('TERMINAL-123')
  await page.locator('.tender-input').fill('1480');await page.keyboard.press('Alt+3')
  await page.locator('.complete:not([disabled])').waitFor();await fits('multiple split payments')
  await page.keyboard.press('F5');assert.equal(await page.getByLabel('Next payment method').evaluate(el=>el===document.activeElement),true)
  await page.screenshot({path:`${out}/split-reference.png`})
  await page.keyboard.press('Alt+Shift+1');assert.equal(await page.locator('.complete').isDisabled(),true)
  await page.locator('.tender-input').fill('1480');await page.keyboard.press('F4');await page.locator('.complete:not([disabled])').waitFor()
  await page.keyboard.press('F8');await page.getByRole('dialog',{name:'Payment options',exact:true}).waitFor()
  await page.keyboard.press('F10');assert.equal(await page.evaluate(()=>submissions.length),0,'No confirmation behind Options')
  await page.keyboard.press('Escape');await page.evaluate(()=>window.defer=true);await page.keyboard.press('F10');await page.locator('.payment-working').waitFor()
  assert.equal(await page.getByRole('progressbar',{name:'Saving sale'}).getAttribute('aria-valuenow'),null,'No invented server percentage')
  assert.equal(await page.locator('.complete').getAttribute('aria-busy'),'true')
  await page.keyboard.press('F10');assert.equal(await page.evaluate(()=>submissions.length),1,'No duplicate while saving')
  await page.screenshot({path:out+'/saving-progress.png'})
  await page.evaluate(()=>window.settle.resolve());await page.locator('.pay-overlay').waitFor({state:'detached'})
  assert.equal(await page.evaluate(()=>submissions.length),1)
  await page.evaluate(()=>window.reset());await page.waitForFunction(()=>!document.querySelector('.pay-body[inert]'))
  await page.keyboard.press('F4');await page.locator('.complete:not([disabled])').waitFor();await page.keyboard.press('F10');await page.locator('.payment-working').waitFor()
  await page.evaluate(()=>window.settle.reject(new Error('Synthetic save failed')));await page.locator('.complete:not([disabled])').waitFor()
  assert.equal(await page.locator('.splits').count(),1,'Failed save preserves tenders')
  assert.equal(await page.locator('.payment-working').count(),0,'Failed save restores the pill')
  await page.evaluate(()=>{window.blocked={'Cash':'Restricted for this item'}})
  await page.evaluate(()=>window.reset());await page.waitForFunction(()=>!document.querySelector('.pay-body[inert]'))
  await page.keyboard.press('F4');assert.equal(await page.locator('.splits').count(),0,'Default tender shortcut respects a blocked method')
  await page.evaluate(()=>fixture.session.permissions.sell=false)
  await page.keyboard.press('Alt+2');assert.equal(await page.locator('.splits').count(),0,'Method shortcuts respect revoked selling permission')
  assert.deepEqual(errors,[])
  console.log('PASS shortcuts, split-reference guards, method paging, options isolation and single completion')
}catch(error){console.error(error);process.exitCode=1}finally{await browser.close();await server.close()}
