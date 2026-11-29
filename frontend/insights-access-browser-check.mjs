// Actual permission editor, navigation and Insights panels; no live users change.
import assert from 'node:assert/strict'
import { mkdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url)), output = path.join(root, '../docs/screenshots/insights-access')
await mkdir(output, { recursive: true })
const options = [['summary','Sales summary'],['products','Products'],['profit','Profit'],['customers','Customers'],['outlets','Outlets'],['cashiers','Cashiers'],['dashboard','Sales dashboard'],['salespeople','Salespeople']]
const management = { users:[{name:'ayesha@example.com',full_name:'Ayesha — Cashier'},{name:'nimal@example.com',full_name:'Nimal — Cashier'}],
  levels:['Use existing roles','Cashier','Supervisor','Manager','Reports only','Custom'],capabilities:[],presets:{Cashier:[]},profiles:[],assignments:[],
  report_management_available:true,report_modes:['Use existing permissions','Off','Selected reports'],report_options:options.map(([key,label])=>({key,label})),
  report_assignments:[{user:'ayesha@example.com',mode:'Use existing permissions',reports:[],revision:'1'},{user:'nimal@example.com',mode:'Use existing permissions',reports:[],revision:'1'}] }
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>#app{display:flex;height:100vh}.test-content{padding:16px;overflow:auto;flex:1;min-width:0}</style></head><body><div id="app"></div><script type="module">
import {createApp,h} from 'vue';import {createPinia} from 'pinia';import {createRouter,createWebHashHistory,RouterView} from 'vue-router';
import UserAccessLevels from '/src/components/UserAccessLevels.vue';import NavRail from '/src/components/NavRail.vue';import InsightsView from '/src/views/InsightsView.vue';import {useSessionStore} from '/src/stores/session';import {call} from '/src/api';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);session.user='manager';session.loaded=true;session.posProfile='SHOWROOM';session.company='Shop';session.currency='LKR';session.availableProfiles=['SHOWROOM'];session.settings.salesperson_mode='Optional';session.settings.enable_sales_commissions=1;
session.permissions={settings:true,is_manager:true,sell:true,sales_reports:true,profit_report:true,cashier_report:true,insights:true,sales_by_person:true};window.notices=[];session.notify=message=>window.notices.push(message);
const router=createRouter({history:createWebHashHistory(),routes:[{path:'/',component:UserAccessLevels},{path:'/insights',component:InsightsView}]});window.test={session,router,call};createApp({render:()=>[h(NavRail),h('main',{class:'test-content'},[h(RouterView)])]}).use(pinia).use(router).mount('#app');
</script></body></html>`
const server = await createServer({root,base:'/',server:{host:'127.0.0.1',port:0,open:false,hmr:false},plugins:[{name:'insights-access-check',configureServer(s){s.middlewares.use('/insights-access-check.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/insights-access-check.html',html))})}}]})
await server.listen()
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true})
const page = await browser.newPage({viewport:{width:1440,height:1000}}), errors = [], calls = [], downloads = []
page.on('pageerror',error=>errors.push(error.message))
page.on('download',download=>downloads.push(download))
await page.route('https://fonts.googleapis.com/**',route=>route.abort())
await page.route('https://fonts.gstatic.com/**',route=>route.abort())
function flags(user) {
  const policy = management.report_assignments.find(row=>row.user===user), admin = user==='manager'
  const reports = Object.fromEntries(options.map(([key])=>[key,policy?.mode==='Off'?false:policy?.mode==='Selected reports'?policy.reports.includes(key)&& (key!=='dashboard'||admin):admin]))
  return {insights_reports:reports,view_insights:Object.values(reports).some(Boolean),sales_reports:['summary','products','customers','outlets'].some(key=>reports[key]),profit_report:reports.profit,cashier_report:reports.cashiers,insights:reports.dashboard,sales_by_person:reports.salespeople}
}
await page.route('**/api/method/**',async route=>{
  const method=route.request().url().split('/').pop(),args=route.request().postDataJSON();calls.push({method,args})
  const user=await page.evaluate(()=>window.test.session.user)
  let message=[]
  if(method.endsWith('get_access_management'))message=management
  else if(method.endsWith('save_user_reports')){
    if(user!=='manager'){await route.fulfill({status:403,json:{exception:'PermissionError: Only managers may change report access.'}});return}
    const row=management.report_assignments.find(row=>row.user===args.user)
    if(args.expected_revision!==row.revision){await route.fulfill({status:409,json:{exception:'This user’s Insights access changed. Refresh before saving.'}});return}
    Object.assign(row,{mode:args.access_mode,reports:args.access_mode==='Selected reports'?args.reports:[],revision:String(Number(row.revision)+1)})
    message={saved:true,...row}
  }else if(method.endsWith('reports.access'))message=flags(user)
  else if(method.startsWith('esafepos.api.reports.')&&method!=='esafepos.api.reports.access'){
    const key=method.split('.').pop()==='sales_summary'?'summary':method.split('.').pop()
    if(!flags(user).insights_reports[key]){await route.fulfill({status:403,json:{exception:'PermissionError: Report access denied.'}});return}
    message={from_date:'2026-11-29',to_date:'2026-11-29',currency:'LKR',totals:{sales:1,returns:0,average_sale:345,net:300,tax:45,total:345,discounts:0,items_sold:1},by:'hour',payments:[{mode_of_payment:'Cash',amount:345}],paid_in:[],series:[{key:'12',sales:1,returns:0,net:300,tax:45,total:345}],shifts:[],differences:[],items:[{key:'SOCKET',label:'Drive socket',item_group:'Tools',sold:1,returned:0,qty:1,net:300,cost:200,profit:100,margin:33.3}],groups:[],brands:[],variants:[],attributes:[],with_profit:flags(user).profit_report}
  }else if(method.endsWith('insights.status'))message={enabled:true,installed:false,compatible:true}
  await route.fulfill({json:{message}})
})
try{
  await page.goto(server.resolvedUrls.local[0]+'insights-access-check.html#/')
  const panel=page.locator('.user-insights')
  await panel.getByLabel('Insights access',{exact:true}).selectOption('Selected reports')
  await panel.getByRole('checkbox',{name:'Sales summary',exact:true}).check()
  await panel.getByRole('checkbox',{name:'Products',exact:true}).check()
  await panel.getByRole('button',{name:'Save report access',exact:true}).click()
  await page.waitForFunction(()=>window.notices.includes('Insights access saved'))
  assert.deepEqual(management.report_assignments[0].reports,['summary','products'])
  await panel.screenshot({path:path.join(output,'manager-desktop.png')})
  await page.setViewportSize({width:390,height:950})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  await panel.screenshot({path:path.join(output,'manager-mobile.png')})
  await panel.getByLabel('Report access for user',{exact:true}).selectOption('nimal@example.com')
  await panel.getByRole('button',{name:'Turn Insights off',exact:true}).click()
  await page.waitForFunction(()=>window.notices.length===2)
  assert.equal(management.report_assignments[1].mode,'Off')
  assert.deepEqual(management.report_assignments[0].reports,['summary','products'])
  await panel.getByLabel('Report access for user',{exact:true}).selectOption('ayesha@example.com')
  assert.equal(await panel.getByRole('checkbox',{name:'Products',exact:true}).isChecked(),true)
  await page.setViewportSize({width:1440,height:1000})
  await page.evaluate(()=>{window.test.session.user='ayesha@example.com';window.test.session.permissions.is_manager=false;return window.test.router.push('/insights')})
  await page.getByRole('button',{name:'Sales summary',exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'Products',exact:true}).count(),1)
  for(const name of ['Profit','Customers','Outlets','Cashiers','Sales dashboard','Salespeople'])assert.equal(await page.locator('.workspace-nav').getByRole('button',{name,exact:true}).count(),0,name)
  assert.equal(calls.filter(call=>call.method.endsWith('insights.status')).length,0)
  await page.screenshot({path:path.join(output,'cashier-desktop.png'),fullPage:true})
  const summaryDownload=page.waitForEvent('download')
  await page.getByRole('button',{name:'Download CSV',exact:true}).click()
  await summaryDownload
  const forbidden=await page.evaluate(async()=>{try{await window.test.call('esafepos.api.reports.profit');return false}catch{return true}})
  assert.equal(forbidden,true)
  const selfGrant=await page.evaluate(async()=>{try{await window.test.call('esafepos.api.user_access.save_user_reports',{user:'ayesha@example.com',access_mode:'Selected reports',reports:['profit'],expected_revision:'2'});return false}catch{return true}})
  assert.equal(selfGrant,true)
  management.report_assignments[0].reports.push('profit')
  await page.evaluate(()=>window.test.session.refreshReportAccess())
  await page.locator('.workspace-nav').getByRole('button',{name:'Products',exact:true}).click()
  await page.locator('.rt thead th').filter({hasText:/^Cost$/}).waitFor()
  management.report_assignments[0].reports=['summary','products']
  await page.evaluate(()=>window.test.session.refreshReportAccess())
  assert.equal(await page.locator('.rt thead th').filter({hasText:/^Cost$/}).count(),0)
  const productsDownload=page.waitForEvent('download')
  await page.getByRole('button',{name:'Download CSV',exact:true}).click()
  const csv=await readFile(await (await productsDownload).path(),'utf8')
  assert.equal(csv.includes('Gross profit'),false)
  assert.equal(csv.includes('Cost'),false)
  const beforeOff=downloads.length
  management.report_assignments[0]={user:'ayesha@example.com',mode:'Off',reports:[],revision:'3'}
  await page.getByRole('button',{name:'Download CSV',exact:true}).click()
  await page.getByRole('heading',{name:'Insights access is off',exact:true}).waitFor()
  assert.equal(downloads.length,beforeOff)
  assert.equal(await page.locator('#pos-navigation').getByRole('link',{name:'Insights',exact:true}).count(),0)
  assert.equal(await page.getByRole('button',{name:'Download CSV',exact:true}).count(),0)
  await page.setViewportSize({width:390,height:844})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  await page.screenshot({path:path.join(output,'off-mobile.png'),fullPage:true})
  assert.deepEqual(errors,[])
  console.log('Insights access checks passed: per-user manager controls, independent selections/off, cashier-only tabs, direct-call denial, no self-grants, live revocation, no dashboard fallback, no CSV after revocation, desktop/mobile layouts.')
}catch(error){console.error({errors,calls:calls.slice(-6),body:(await page.locator('body').innerText()).slice(0,3000)});await page.screenshot({path:path.join(output,'failure.png'),fullPage:true});throw error}
finally{await browser.close();await server.close()}
