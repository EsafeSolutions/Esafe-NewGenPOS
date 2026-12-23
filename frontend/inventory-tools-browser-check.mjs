import assert from 'node:assert/strict'
import {createServer} from 'vite'
import {mkdir} from 'node:fs/promises'
const {chromium}=await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html='<html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="app"></div><script type="module" src="/src/inventory/main.js"></script></body></html>'
const server=await createServer({base:'/',cacheDir:'node_modules/.vite-inventory-tools-check',server:{host:'127.0.0.1',port:0},plugins:[{name:'inventory-tools-check',configureServer(s){s.middlewares.use('/tools-test',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/tools-test',html))})}}]})
await server.listen()
const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],calls=[]
  let created=null,saved=null,buying=null,promo=null,edit=true,rule=false
  const detail=()=>({item_code:created?.item_code||'RICE',item_name:created?.item_name||'Basmati rice',stock_uom:'Kg',item_group:'Food',brand:'',description:'',image:'',disabled:false,is_stock_item:true,is_sales_item:true,is_purchase_item:true,has_variants:false,can_edit_item:true,can_edit_prices:true,currency:'LKR',price_list:'Retail',selling_units:[],barcodes:[],units:[{uom:'Kg',factor:1,price:75,active_price:75,has_explicit_price:true,editable:true}]})
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
  await page.route('**/api/method/**',async route=>{
    const req=route.request(),url=new URL(req.url()),method=url.pathname.split('.').pop(),args=req.method()==='POST'?req.postDataJSON():Object.fromEntries(url.searchParams)
    calls.push(url.pathname)
    let message={}
    if(method==='bootstrap')message={profiles:['Till']}
    else if(method==='workspace')message={user:'manager',permissions:{edit_items:edit,stock_count:edit},currency:'LKR',price_list:'Retail'}
    else if(method==='editor_options')message={item_groups:['Food'],brands:[],uoms:['Kg','Nos'],stock_uoms:['Kg','Nos'],price_lists:[{name:'Retail',currency:'LKR'}],default_price_list:'Retail',can_create_items:true,can_edit_prices:true,can_view_stock:true,warehouses:['Main','Branch']}
    else if(method==='search_items')message=args.item_type==='template'?[]:[{name:detail().item_code,item_name:detail().item_name,stock_uom:'Kg',item_group:'Food'}]
    else if(method==='item_details')message=detail()
    else if(method==='create_item'){created=args;message={item_code:args.item_code}}
    else if(method==='save_item'){saved=args;message=detail()}
    else if(method==='commercial')message={price_lists:[{name:'Buying',currency:'LKR'}],price_list:'Buying',rate:45,modified:'v1',uom:'Kg',can_save_price:true,can_create_discount:true,rules:rule?[{name:'PROMO',title:'Rice offer',status:'Active',discount_type:'Percentage',discount_value:10,modified:'p1',can_edit:true}]:[]}
    else if(method==='save_buying_price'){buying=args;message={name:'PRICE'}}
    else if(method==='add_discount'){promo=args;rule=true;message={name:'PROMO'}}
    else if(method==='warehouse_stock')message={stock_uom:'Kg',can_receive:true,can_adjust:true,can_transfer:true,can_view_movements:true,rows:[{warehouse:'Main',actual_qty:12,reserved_qty:0,available_qty:12},{warehouse:'Branch',actual_qty:0,reserved_qty:0,available_qty:0}]}
    else if(method==='options')message={attributes:[],item_groups:['Food'],stock_uoms:['Kg']}
    else if(method==='count_setup')message={warehouses:['Main'],warehouse:'Main',downloads:[]}
    else if(method==='count_sessions')message=[]
    else if(method==='stock_expiry')message={rows:[],next_start:null,as_of:'2026-12-23'}
    await route.fulfill({json:{message}})
  })
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port+'/tools-test#tools')
  await page.getByRole('button',{name:'Add item',exact:true}).waitFor()
  await page.getByRole('button',{name:'Add item',exact:true}).click()
  await page.getByLabel('Item code',{exact:true}).fill('NEW-RICE')
  await page.getByLabel('Item name',{exact:true}).fill('New rice')
  await page.getByLabel('Category',{exact:false}).last().selectOption('Food')
  await page.getByLabel('Stock unit',{exact:false}).selectOption('Kg')
  await page.getByRole('button',{name:'Create item',exact:true}).click()
  await page.getByRole('heading',{name:'New rice',exact:true}).waitFor()
  assert.equal(created.pos_profile,'Till')
  const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aS/0AAAAASUVORK5CYII=','base64')
  await page.getByLabel('Choose product image',{exact:true}).setInputFiles({name:'rice.png',mimeType:'image/png',buffer:png})
  await page.getByRole('button',{name:'Save changes',exact:true}).click()
  await page.getByText('Item saved',{exact:true}).waitFor()
  assert.ok(saved.image_content);assert.equal(saved.item_code,'NEW-RICE')
  await page.getByLabel('Buying price / Kg',{exact:true}).fill('48')
  await page.getByRole('button',{name:'Save buying price',exact:true}).click()
  await page.getByText('Buying price saved.',{exact:true}).waitFor()
  assert.equal(buying.expected_modified,'v1');assert.equal(Number(buying.rate),48)
  await page.getByLabel('Discount title',{exact:true}).fill('Rice offer')
  await page.getByRole('button',{name:'Create automatic discount',exact:true}).click()
  await page.getByText('Automatic discount created.',{exact:true}).waitFor()
  assert.equal(promo.item_code,'NEW-RICE');assert.equal(promo.pos_profile,'Till');assert.equal(promo.discount_type,'Percentage')
  await mkdir('../docs/screenshots/inventory-tools',{recursive:true})
  await page.screenshot({path:'../docs/screenshots/inventory-tools/desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  await page.locator('.commercial-settings').scrollIntoViewIfNeeded()
  await page.screenshot({path:'../docs/screenshots/inventory-tools/mobile-prices.png'})
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  const tools=page.getByRole('navigation',{name:'Item and stock tools'})
  await tools.getByRole('button',{name:'Stock & transfers',exact:true}).click()
  await page.getByRole('button',{name:/New rice/}).click()
  await page.getByRole('button',{name:'Transfer stock',exact:true}).waitFor()
  await page.getByRole('button',{name:'Add to warehouse',exact:true}).waitFor()
  await tools.getByRole('button',{name:'Variants',exact:true}).click();await page.getByRole('heading',{name:'Item templates',exact:true}).first().waitFor()
  await tools.getByRole('button',{name:'Expiry',exact:true}).click();await page.getByRole('heading',{name:'Stock expiry',exact:true}).waitFor()
  await tools.getByRole('button',{name:'Stock count',exact:true}).click();await page.locator('.count').waitFor()
  edit=false;await page.getByRole('button',{name:'Refresh access',exact:true}).click()
  await page.getByText('Your account has no item or stock editing tools.',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'Add item',exact:true}).count(),0)
  assert.ok(!calls.some(p=>/api.session.bootstrap|get_full_catalog|get_items$/.test(p)))
  assert.deepEqual(errors,[])
  console.log('PASS standalone item creation, image upload, buying price, automatic discount, stock tools, mobile layout and revoked access')
}finally{await browser.close();await server.close()}
