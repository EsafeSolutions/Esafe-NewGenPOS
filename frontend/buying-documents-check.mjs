// Native buying workspace fixtures; never posts real ERP stock or accounting.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const root = path.dirname(fileURLToPath(import.meta.url)), output = path.join(root, '../docs/screenshots/buying-flow')
await mkdir(output, { recursive: true })
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app" style="display:flex;height:100dvh"></div><script type="module">
import {createApp} from 'vue';import {createPinia} from 'pinia';import BuyingView from '/src/views/BuyingView.vue';import {useSessionStore} from '/src/stores/session.js';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia);session.posProfile='Till';session.company='Weerakoon Agro';session.currency='LKR';session.settings.enable_buying=1;session.permissions={buying:true};window.test={session};createApp(BuyingView).use(pinia).mount('#app');</script></body></html>`
const server = await createServer({ root, base: '/', cacheDir: 'node_modules/.vite-buying-documents', server: { host: '127.0.0.1', port: 0, open: false }, plugins: [{ name: 'buying-documents-check', configureServer(s) { s.middlewares.use('/buying-documents-check.html', async (req, res) => { res.setHeader('Content-Type', 'text/html');res.end(await s.transformIndexHtml('/buying-documents-check.html', html)) }) } }] })
await server.listen()
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });page.setDefaultTimeout(15000)
const errors=[],calls=[],posted=new Map(),records=new Map()
let canOrders=true,loseSave=false,sequence=1,tick=0
const kinds=['Material Request','Request for Quotation','Supplier Quotation','Purchase Order','Purchase Receipt','Purchase Invoice','Payment Entry','Landed Cost Voucher','Blanket Order']
const field=(name,label,type='Data',extra={})=>({name,label,type,readonly:false,required:false,options:'',...extra})
function fields(kind) {return [field('company','Company','Link',{options:'Company',readonly:true}),field('supplier','Supplier','Link',{options:'Supplier',required:true}),field('posting_date','Posting date','Date',{required:true}),field('schedule_date','Required by','Date'),field('currency','Currency','Data',{readonly:true}),field('grand_total','Grand total','Currency',{readonly:true}),...(kind==='Purchase Invoice'?[field('update_stock','Update stock','Check')]:[]),field('items','Items','Table',{fields:[field('item_code','Item code','Link',{options:'Item',required:true}),field('qty','Quantity','Float',{required:true}),field('rate','Unit cost','Currency',{required:true}),field('warehouse','Warehouse','Link',{options:'Warehouse',required:true}),field('purchase_order','Purchase order','Data',{readonly:true}),field('purchase_receipt','Purchase receipt','Data',{readonly:true})]}),field('notes','Notes','Small Text')]}
function add(kind,name,values={}) {const row={doctype:kind,name,company:'Weerakoon Agro',supplier:'Greenfield Supplies',posting_date:'2026-12-19',schedule_date:'2026-12-20',currency:'LKR',docstatus:1,modified:'v'+(++tick),grand_total:1000,outstanding_amount:0,items:[{name:name+'-ROW',item_code:'RICE',qty:10,rate:100,warehouse:'Stores - WA'}],...values};records.set(kind+':'+name,row);return row}
add('Purchase Order','PO-001',{per_received:50,per_billed:40})
add('Purchase Receipt','PR-001',{grand_total:500,per_billed:80,items:[{name:'PR-ROW',item_code:'RICE',qty:5,rate:100,warehouse:'Stores - WA',purchase_order:'PO-001'}]})
add('Purchase Invoice','PI-001',{grand_total:400,outstanding_amount:200,items:[{name:'PI-ROW',item_code:'RICE',qty:4,rate:100,warehouse:'Stores - WA',purchase_order:'PO-001',purchase_receipt:'PR-001'}]})
add('Purchase Invoice','PI-002',{supplier:'Blue Seed Company',grand_total:250,outstanding_amount:0,update_stock:1})
add('Payment Entry','PAY-001',{grand_total:200,items:[],references:[{reference_doctype:'Purchase Invoice',reference_name:'PI-001'}]})
for(let i=3;i<=52;i++)add('Purchase Invoice','PI-'+String(i).padStart(3,'0'),{supplier:i%2?'Greenfield Supplies':'Blue Seed Company',grand_total:100,outstanding_amount:100})
function pack(doc){return {document:structuredClone(doc),fields:fields(doc.doctype),actions:{write:doc.docstatus===0,submit:doc.docstatus===0,cancel:false,workflow:[],next:doc.docstatus===1?(doc.doctype==='Purchase Order'?['Purchase Receipt','Purchase Invoice']:doc.doctype==='Purchase Receipt'?['Purchase Invoice']:[]):[]}}}
function summary(doc){return {doctype:doc.doctype,name:doc.name,docstatus:doc.docstatus,status:doc.docstatus===0?'Draft':doc.docstatus===2?'Cancelled':doc.outstanding_amount>0?'Unpaid':'Submitted',date:doc.posting_date,supplier:doc.supplier,currency:'LKR',total:doc.grand_total,outstanding:doc.outstanding_amount,received:doc.per_received,billed:doc.per_billed}}
function graph(doc){const connected=new Set([doc.doctype+':'+doc.name]),edges=[];for(let round=0;round<7;round++)for(const row of records.values()){const key=row.doctype+':'+row.name;for(const item of row.items||[])for(const [field,type]of[['purchase_order','Purchase Order'],['purchase_receipt','Purchase Receipt']]){if(item[field]){const parent=type+':'+item[field];if(connected.has(parent)||connected.has(key)){connected.add(parent);connected.add(key);if(!edges.some(edge=>edge.from===parent&&edge.to===key))edges.push({from:parent,to:key,field})}}}for(const ref of row.references||[]){const parent=ref.reference_doctype+':'+ref.reference_name;if(connected.has(parent)||connected.has(key)){connected.add(parent);connected.add(key);if(!edges.some(edge=>edge.from===parent&&edge.to===key))edges.push({from:parent,to:key,field:'reference_name'})}}}
 const nodes=[...connected].map(key=>({...summary(records.get(key)),id:key})),order=nodes.find(row=>row.doctype==='Purchase Order'),invoice=nodes.find(row=>row.doctype==='Purchase Invoice'),received=order?.received||0,billed=order?.billed||0,settled=invoice?100*(invoice.total-invoice.outstanding)/invoice.total:0
 const stages=['Request','Enquiry','Quotation','Order','Receive','Invoice','Settle'].map((label,i)=>({label,documents:[],state:i===3&&order?'complete':i===4&&received>0?'partial':i===5&&billed>0?'partial':i===6&&settled>0?'partial':'unlinked',percent:i===4?received:i===5?billed:i===6?settled:0}))
 return {nodes,connections:edges,stages,percent:Math.round((received+billed+settled)/3*10)/10,truncated:false}}
await page.route('https://fonts.googleapis.com/**',r=>r.abort());await page.route('https://fonts.gstatic.com/**',r=>r.abort());page.on('pageerror',e=>errors.push(e.message))
await page.route('**/api/method/**',async route=>{const method=route.request().url().split('.').pop(),args=route.request().postDataJSON();calls.push({method,args});let message
 if(method==='options')message={company:'Weerakoon Agro',currency:'LKR',today:'2026-12-19',warehouse:'Stores - WA',warehouses:['Stores - WA'],can_create_invoice:true,can_read_orders:canOrders,cost_accounts:[],payment_modes:[],supplier_groups:[]}
 if(method==='search_suppliers')message=[]
 if(method==='catalogue')message={kinds:kinds.filter(kind=>canOrders||kind!=='Purchase Order').map(name=>({name,create:true})),other_options:[{name:'Buying Settings',route:'/app/buying-settings'}],stages:[],today:'2026-12-19'}
 if(method==='list_documents'){let rows=[...records.values()].filter(row=>row.doctype===args.doctype&&(!args.search||JSON.stringify(row).toLowerCase().includes(args.search.toLowerCase()))&&(!args.status||row.docstatus===({Draft:0,Submitted:1,Cancelled:2}[args.status])));message={rows:rows.slice(args.start,args.start+50).map(summary),has_more:rows.length>args.start+50,currency:'LKR'}}
 if(method==='get_document')message=pack(records.get(args.doctype+':'+args.name))
 if(method==='document_flow')message=graph(records.get(args.doctype+':'+args.name))
 if(method==='document_template'){let doc={doctype:args.doctype,name:null,modified:null,docstatus:0,company:'Weerakoon Agro',supplier:'',posting_date:'2026-12-19',schedule_date:'2026-12-20',currency:'LKR',grand_total:0,items:[],update_stock:0};if(args.source){const source=records.get(args.source.doctype+':'+args.source.name);doc.supplier=source.supplier;doc.items=source.items.map(row=>({...row,name:null,_row_key:'SOURCE-'+row.name,purchase_order:args.source.doctype==='Purchase Order'?source.name:row.purchase_order,purchase_receipt:args.source.doctype==='Purchase Receipt'?source.name:null}));doc.grand_total=doc.items.reduce((sum,row)=>sum+row.qty*row.rate,0)}message=pack(doc)}
 if(method==='search_link')message=(args.fieldname==='supplier'?['Greenfield Supplies','Blue Seed Company']:args.fieldname==='item_code'?['RICE']:args.fieldname==='warehouse'?['Stores - WA']:['Weerakoon Agro']).filter(name=>!args.search||name.toLowerCase().includes(String(args.search).toLowerCase())).map(name=>({name}))
 if(method==='preview_document'){const base=args.name?structuredClone(records.get(args.doctype+':'+args.name)):{doctype:args.doctype,name:null,docstatus:0,company:'Weerakoon Agro',currency:'LKR',modified:null};const doc={...base,...args.values};doc.grand_total=(doc.items||[]).reduce((sum,row)=>sum+row.qty*row.rate,0);message=pack(doc)}
 if(method==='save_document'){
  if(!posted.has(args.idempotency_key)){let doc=args.name?records.get(args.doctype+':'+args.name):{doctype:args.doctype,name:'NEW-'+(++sequence),docstatus:0,company:'Weerakoon Agro',currency:'LKR'};let sourceRows=doc.items||[];if(args.source){const original=records.get(args.source.doctype+':'+args.source.name);sourceRows=original.items.map(row=>({...row,purchase_order:args.source.doctype==='Purchase Order'?original.name:row.purchase_order,purchase_receipt:args.source.doctype==='Purchase Receipt'?original.name:row.purchase_receipt}))}Object.assign(doc,args.values);doc.modified='v'+(++tick);doc.items=(doc.items||[]).map((row,i)=>({...sourceRows[i],...row,name:row.name||doc.name+'-ROW-'+i}));doc.grand_total=doc.items.reduce((sum,row)=>sum+row.qty*row.rate,0);doc.outstanding_amount=doc.doctype==='Purchase Invoice'?doc.grand_total:0;records.set(doc.doctype+':'+doc.name,doc);posted.set(args.idempotency_key,pack(doc))}
  message=posted.get(args.idempotency_key);if(loseSave){loseSave=false;await route.abort('failed');return}
 }
 if(method==='document_action'){if(!posted.has(args.idempotency_key)){const doc=records.get(args.doctype+':'+args.name);doc.docstatus=args.action==='Submit'?1:2;doc.modified='v'+(++tick);posted.set(args.idempotency_key,pack(doc))}message=posted.get(args.idempotency_key)}
 await route.fulfill({json:{message}})
})
async function shot(name){await page.screenshot({path:path.join(output,name),fullPage:true})}
try{
 await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/buying-documents-check.html`)
 await page.getByRole('button',{name:'All purchase invoices',exact:true}).click()
 await page.getByRole('button',{name:'PI-001',exact:true}).waitFor()
 assert.ok(await page.getByText('Blue Seed Company',{exact:true}).count()>0)
 assert.equal(calls.find(row=>row.method==='list_documents').args.supplier,undefined)
 await shot('all-invoices-desktop.png')
 await page.setViewportSize({width:390,height:844});await shot('all-invoices-mobile.png');assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)
 await page.getByRole('button',{name:'Next',exact:true}).click();await page.getByRole('button',{name:'PI-052',exact:true}).waitFor();assert.equal(calls.filter(row=>row.method==='list_documents').at(-1).args.start,50)
 await page.setViewportSize({width:1440,height:1050})
 await page.getByRole('button',{name:'Purchase orders',exact:true}).click();await page.getByRole('button',{name:'PO-001',exact:true}).click()
 await page.getByRole('progressbar',{name:'Buying flow progress'}).waitFor();assert.equal(await page.getByRole('progressbar').getAttribute('aria-valuenow'),'46.7')
 assert.match(await page.locator('.buying-flow-nodes').innerText(),/PR-001/);assert.doesNotMatch(await page.locator('.buying-flow-nodes').innerText(),/PI-002/)
 await shot('order-flow-desktop.png')
 await page.setViewportSize({width:390,height:844});await page.locator('.buying-flow-meter').scrollIntoViewIfNeeded();await shot('order-flow-mobile.png');assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)
 await page.getByRole('button',{name:'Close document',exact:true}).click();await page.getByRole('button',{name:'New purchase order',exact:true}).click()
 await page.getByLabel('Supplier',{exact:false}).fill('Greenfield Supplies')
 await page.getByRole('button',{name:'Add items',exact:true}).click()
 await page.getByLabel('Item code',{exact:false}).fill('RICE');await page.getByLabel('Quantity',{exact:false}).fill('5');await page.getByLabel('Unit cost',{exact:false}).fill('100');await page.getByLabel('Warehouse',{exact:false}).fill('Stores - WA')
 await page.getByRole('button',{name:'Recalculate',exact:true}).click();await page.waitForFunction(()=>document.querySelector('input[disabled][type=number]')?.value==='500');
 await shot('new-order-mobile.png');await page.setViewportSize({width:1440,height:1050});await shot('new-order-desktop.png')
 loseSave=true;await page.getByRole('button',{name:'Save draft',exact:true}).click();await page.getByRole('button',{name:'Check document result',exact:true}).waitFor();await page.getByRole('button',{name:'Check document result',exact:true}).click();await page.getByRole('status').filter({hasText:'Buying document NEW-2 updated'}).waitFor()
 assert.equal([...records.values()].filter(row=>row.doctype==='Purchase Order'&&row.name==='NEW-2').length,1)
 await page.getByRole('button',{name:'Submit document',exact:true}).click();await page.getByRole('button',{name:'Create purchase receipt',exact:true}).waitFor();await page.getByRole('button',{name:'Create purchase receipt',exact:true}).click()
 await page.getByLabel('Quantity',{exact:false}).fill('2');await page.getByRole('button',{name:'Save draft',exact:true}).click();await page.getByRole('status').filter({hasText:'Buying document NEW-3 updated'}).waitFor();await page.getByRole('button',{name:'Submit document',exact:true}).click();await page.getByRole('button',{name:'Create purchase invoice',exact:true}).waitFor();await page.getByRole('button',{name:'Create purchase invoice',exact:true}).click()
 assert.equal(await page.getByLabel('Update stock',{exact:false}).isChecked(),false)
 await page.getByRole('button',{name:'Save draft',exact:true}).click();await page.getByRole('status').filter({hasText:'Buying document NEW-4 updated'}).waitFor()
 const invoice=records.get('Purchase Invoice:NEW-4');assert.equal(invoice.items[0].purchase_receipt,'NEW-3');assert.equal(invoice.items[0].purchase_order,'NEW-2');assert.equal(invoice.items[0].qty,2)
 await page.evaluate(()=>{test.session.offline=true});assert.equal(await page.getByRole('button',{name:'Submit document',exact:true}).isDisabled(),true)
 await page.evaluate(()=>{test.session.offline=false});await page.getByRole('heading',{name:'NEW-4',exact:true}).waitFor()
 await page.getByRole('button',{name:'Purchase orders',exact:true}).click();await page.getByRole('button',{name:'New purchase order',exact:true}).click();await page.getByLabel('Supplier',{exact:false}).fill('Unsaved supplier')
 page.once('dialog',dialog=>dialog.dismiss());await page.getByRole('button',{name:'Supplier accounts',exact:true}).click();assert.equal(await page.getByLabel('Supplier',{exact:false}).inputValue(),'Unsaved supplier')
 page.once('dialog',dialog=>dialog.accept());await page.getByRole('button',{name:'Supplier accounts',exact:true}).click();await page.getByRole('heading',{name:'Suppliers',exact:true}).waitFor()
 canOrders=false;await page.reload();await page.getByRole('button',{name:'All purchase invoices',exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'Purchase orders',exact:true}).count(),0)
 assert.deepEqual(errors,[])
 console.log('PASS all-supplier invoices/pagination, permission-aware buying tabs, native order draft/submit, receipt/invoice mapping, partial progress and real connections, lost-response retry, offline and unsaved-draft guards, desktop/mobile screenshots')
}finally{await browser.close();await server.close()}
