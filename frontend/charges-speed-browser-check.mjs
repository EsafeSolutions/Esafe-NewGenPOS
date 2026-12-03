import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { createServer } from 'vite'
const { chromium } = await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html = `<!doctype html><html><meta name="viewport" content="width=device-width,initial-scale=1"><body><div id="app"></div><script type="module">
import {createApp,h} from 'vue'; import {createPinia} from 'pinia';import ProductGrid from '/src/components/ProductGrid.vue';import {useSessionStore} from '/src/stores/session';import {useCatalogStore} from '/src/stores/catalog';import {useCartStore} from '/src/stores/cart';import '/src/styles.css';
const pinia=createPinia(),session=useSessionStore(pinia),catalog=useCatalogStore(pinia),cart=useCartStore(pinia);
Object.assign(session,{company:'Shop',posProfile:'Till',promotions:[],taxes:[],settings:{enable_speed_add:1,pos_custom_charges:[{label:'VAT',enabled:true,company:'Shop',kind:'Percent',amount:18},{label:'Transport',enabled:true,company:'Shop',kind:'Fixed',amount:50},{label:'Other company',enabled:true,company:'Other',kind:'Fixed',amount:999}]}});
catalog.items=[{item_code:'TEST',item_name:'Sample product',price:1000,is_stock_item:0}];catalog.hasMore=false;cart.lines=[{item_code:'TEST',item_name:'Sample product',qty:1,price:1000}];window.test={session,cart};
createApp({render:()=>h(ProductGrid)}).use(pinia).mount('#app');</script></body></html>`
const server=await createServer({root:process.cwd(),base:'/',server:{host:'127.0.0.1',port:0},plugins:[{name:'check',configureServer(s){s.middlewares.use('/speed-check',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/speed-check',html))})}}]});await server.listen();
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
try{const page=await browser.newPage();await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/speed-check`);await page.getByRole('button',{name:'Speed add item Create and sell now'}).waitFor();
assert.equal(await page.evaluate(()=>window.test.cart.taxBreakdown.exclusiveTotal),230);
assert.equal(await page.evaluate(()=>window.test.cart.total),1230);
await mkdir('../docs/screenshots/charges-speed-add',{recursive:true});for(const [name,width]of [['desktop',1440],['mobile',390]]){await page.setViewportSize({width,height:850});await page.screenshot({path:`../docs/screenshots/charges-speed-add/${name}.png`});}
assert.equal(await page.locator('.grid > :first-child').innerText(),'Speed add item\nCreate and sell now');
await page.evaluate(()=>window.test.session.offline=true);assert.equal(await page.getByRole('button',{name:'Speed add item Create and sell now'}).isDisabled(),true);
await page.evaluate(()=>window.test.session.settings.enable_speed_add=0);await page.getByRole('button',{name:'Speed add item Create and sell now'}).waitFor({state:'hidden'});
console.log('Passed charge totals, company isolation, first tile, setting toggle, offline disable; desktop/mobile screenshots.');
}finally{await browser.close();server.httpServer.closeAllConnections?.();await server.close()}
