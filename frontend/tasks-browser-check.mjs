// Real Vue task manager and alarm flows with deterministic API fixtures.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || './.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url))
const output = path.join(root, '../docs/screenshots/tasks')
await mkdir(output, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="overflow:auto"><div id="app"></div><script type="module">
import {createApp,h} from 'vue';import {createPinia} from 'pinia';import {createRouter,createWebHashHistory} from 'vue-router';
import TasksView from '/src/views/TasksView.vue';import TaskAlarms from '/src/components/TaskAlarms.vue';import {useSessionStore} from '/src/stores/session.js';import {useTasksStore} from '/src/stores/tasks.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),tasks=useTasksStore(pinia);Object.assign(session,{loaded:true,user:'manager@example.com',posProfile:'Showroom',company:'ESAFE Retail'});window.test={session,tasks};
const router=createRouter({history:createWebHashHistory(),routes:[{path:'/:pathMatch(.*)*',component:TasksView}]});
createApp({render:()=>h('main',[h(TasksView),h(TaskAlarms)])}).use(pinia).use(router).mount('#app');
</script></body></html>`
const server = await createServer({root,base:'/',cacheDir:'node_modules/.vite-tasks-check',server:{host:'127.0.0.1',port:0,open:false},plugins:[{name:'tasks-check',configureServer(s){s.middlewares.use('/tasks-check.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/tasks-check.html',html))})}}]})
await server.listen()
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true})
const page = await browser.newPage({viewport:{width:1440,height:1000}})
page.setDefaultTimeout(12000)
const errors=[], calls=[], tasks=[]
let failSave=false, manager=true
const automatic=[{id:'cheque:CHQ-1',title:'Deposit cheque 004218',customer:'Harbour Wholesale',due_date:'2026-12-03',remind_at:'2026-12-02 09:00:00',source:'Cheque',source_name:'CHQ-1',source_status:'Received',amount:125000,currency:'LKR'}, {id:'invoice:INV-4',title:'Collect invoice INV-4',customer:'City Grocers',due_date:'2026-12-04',remind_at:'2026-12-04 09:00:00',source:'Invoice',source_name:'INV-4',amount:42000,currency:'LKR'}]
page.on('pageerror', e=>errors.push(e.message))
await page.route('https://fonts.googleapis.com/**',r=>r.abort())
await page.route('https://fonts.gstatic.com/**',r=>r.abort())
await page.route('**/api/method/**',async route=>{
  const url=route.request().url(),method=url.split('.').pop(),args=route.request().postDataJSON();calls.push({url,method,args})
  assert.ok(url.includes('/esafepos.api.tasks.'),'API must use the whitelisted namespace')
  let message
  if(method==='list_tasks') message={tasks:args.pos_profile==='Showroom'?tasks:[],automatic:args.pos_profile==='Showroom'?automatic:[],server_now:'2026-12-03 10:30:00',today:'2026-12-03',timezone:'Asia/Colombo',user:'manager@example.com',can_manage:manager,truncated:false}
  else if(method==='search_links') message=args.kind==='Customer'?[{name:'CUST-1',label:'Harbour Wholesale'}]:[{name:'EMP-1',label:'Nimal Perera'}]
  else if(method==='save_task') {
    if(failSave) return route.fulfill({status:403,json:{exception:'PermissionError: Task access was removed'}})
    const input=typeof args.payload==='string'?JSON.parse(args.payload):args.payload
    let row=tasks.find(r=>r.name===input.name)
    if(!row) {row={name:'TASK-1',owner:'manager@example.com'};tasks.push(row)}
    Object.assign(row,input,{name:'TASK-1',assigned_user:'nimal@example.com',modified:'2026-12-03 10:31:00'})
    message=row
  } else throw new Error('Unexpected method '+method)
  await route.fulfill({json:{message}})
})
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/tasks-check.html`, {waitUntil:'domcontentloaded',timeout:60000})
  await page.getByRole('heading',{name:'Deposit cheque 004218'}).waitFor()
  await page.getByRole('button',{name:'Snooze 15 min'}).click()
  assert.equal(await page.locator('.task-alarm').count(),0)
  await page.evaluate(()=>window.test.tasks.check())
  assert.equal(await page.locator('.task-alarm').count(),0,'snooze prevents immediate repeats')
  await page.getByRole('button',{name:'Add task',exact:true}).click()
  await page.getByLabel('Task',{exact:true}).fill('Call customer before depositing cheque')
  await page.getByLabel('Due date',{exact:true}).fill('2026-12-05')
  await page.getByLabel('Reminder time (site time)',{exact:true}).fill('2026-12-04T09:00')
  await page.getByPlaceholder('Search customers').fill('Harbour')
  await page.getByLabel('Selected customer',{exact:true}).selectOption('CUST-1')
  await page.getByPlaceholder('Search employees').fill('Nimal')
  await page.getByLabel('Assigned employee',{exact:true}).selectOption('EMP-1')
  await page.getByLabel('Notes',{exact:true}).fill('Confirm funds with accounts and hand over the deposit slip.')
  failSave=true
  await page.getByRole('button',{name:'Save task',exact:true}).click()
  await page.getByRole('alert').filter({hasText:'Task access was removed'}).waitFor()
  assert.equal(await page.getByLabel('Task',{exact:true}).inputValue(),'Call customer before depositing cheque')
  failSave=false
  await page.getByRole('button',{name:'Save task',exact:true}).click()
  await page.getByRole('heading',{name:'Call customer before depositing cheque'}).waitFor()
  assert.equal(tasks[0].customer,'CUST-1');assert.equal(tasks[0].employee,'EMP-1')
  await page.screenshot({path:path.join(output,'tasks-desktop.png'),fullPage:true})
  await page.setViewportSize({width:390,height:844})
  await page.screenshot({path:path.join(output,'tasks-mobile.png'),fullPage:true})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'mobile must not overflow')
  await page.getByRole('button',{name:'Open task',exact:true}).click()
  await page.screenshot({path:path.join(output,'task-editor-mobile.png'),fullPage:true})
  await page.getByRole('button',{name:'Close',exact:true}).click()
  await page.evaluate(()=>{window.test.session.offline=true})
  assert.equal(await page.getByRole('button',{name:'Add task',exact:true}).isDisabled(),true)
  await page.evaluate(()=>{window.test.session.offline=false})
  await page.getByRole('button',{name:'Complete',exact:true}).click()
  await page.getByRole('heading',{name:'Call customer before depositing cheque'}).waitFor({state:'hidden'})
  await page.getByLabel('Show',{exact:true}).selectOption('closed')
  await page.getByRole('heading',{name:'Call customer before depositing cheque'}).waitFor()
  // Employee recipients can update progress but cannot edit/reassign content.
  manager=false;tasks[0].owner='other@example.com'
  await page.getByRole('button',{name:'Refresh',exact:true}).click()
  await page.getByRole('button',{name:'Open task',exact:true}).click()
  assert.equal(await page.getByLabel('Task',{exact:true}).isDisabled(),true)
  assert.equal(await page.getByLabel('Status',{exact:true}).isEnabled(),true)
  await page.evaluate(()=>{window.test.session.posProfile='Other outlet'})
  await page.locator('dialog').waitFor({state:'hidden'})
  await page.waitForFunction(()=>window.test.tasks.data?.tasks.length===0)
  assert.equal(await page.locator('.task-alarm').count(),0)
  assert.deepEqual(errors,[])
  console.log('Tasks browser checks passed: customer/employee assignment, save failure/retry, snooze, completion, assignee restrictions, offline/outlet isolation, desktop/mobile screenshots.')
} catch (error) { console.error(error); process.exitCode=1 }
finally { await browser.close(); server.httpServer.closeAllConnections?.(); await server.close() }
