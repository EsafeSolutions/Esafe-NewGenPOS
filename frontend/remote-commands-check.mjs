import assert from 'node:assert/strict'
import { createServer } from 'vite'
const {chromium}=await import('./.label-test-tools/node_modules/playwright/index.mjs')
const html=`<!doctype html><div id="app"></div><script type="module">
import {createRemoteCommandRunner,terminalIdle} from '/src/remoteCommands.js';
window.createHarness=()=>{
 const settings=new Map(),calls=[],session={loaded:true,posProfile:'Till',user:'cashier',settings:{enable_till_lock:true},queuedCount:0,refusedCount:0,lockTill(){this.locked=true},async flushQueue(){this.queuedCount=0}},cart={lines:[]},manager={state:{jobs:[],busy:false,connection:'connected'},async connect(){calls.push('connect')},async refreshPrinters(){calls.push('discover')},async applyRemoteBinding(profile,value,guard){guard();calls.push('configure');this.configuration=value}};
 const journal={async settings(){return [...settings.values()].map(value=>structuredClone(value))},async setting(key){return settings.has(key)?structuredClone(settings.get(key)):undefined},async saveSetting(key,value){settings.set(key,structuredClone(value))}};
 let command,claimed=false,failAck=false,reloads=0,claims=0;
 const send=async(method,args)=>{calls.push(method.split('.').at(-1));if(method.endsWith('claim_command')){claims++;if(claimed)return {command:null};claimed=true;return {command:{...command,claim_id:'claim',configuration:{receipt:'approved'}}}}if(method.endsWith('acknowledge_command')&&failAck)throw Error('ERP down');return {ok:true}};
 const locks={async request(key,fn){return fn()}},doc={querySelector(){return null},activeElement:null};
 const runner=createRemoteCommandRunner({session,cart,manager,journal,send,token:()=> 'token',reload:()=>{reloads++},doc,locks});
 return {session,cart,manager,calls,journal,runner,doc,setCommand(action,overrides={}){command={id:crypto.randomUUID(),profile:'Till',action,expires_at:Date.now()/1000+600,...overrides};claimed=false;return command},set failAck(value){failAck=value},get reloads(){return reloads},get claims(){return claims}};
};window.ready=true;
</script>`
const server=await createServer({root:import.meta.dirname,base:'/',server:{host:'127.0.0.1',port:0,hmr:false},plugins:[{name:'remote-test',configureServer(s){s.middlewares.use('/remote-test.html',async(req,res)=>{res.setHeader('Content-Type','text/html');res.end(await s.transformIndexHtml('/remote-test.html',html))})}}]});await server.listen()
const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'}),page=await browser.newPage()
try{
 await page.goto('http://127.0.0.1:'+server.httpServer.address().port+'/remote-test.html');await page.waitForFunction(()=>window.ready)
 const result=await page.evaluate(async()=>{
  const checks=[];let h=createHarness(),command=h.setCommand('restart_pos');h.cart.lines=[{item_code:'item'}];await h.runner.run(command);checks.push(h.claims===0&&h.reloads===0);h.cart.lines=[];h.manager.state.jobs=[{state:'unknown'}];await h.runner.run(command);checks.push(h.claims===0);h.manager.state.jobs=[];h.session.queuedCount=1;await h.runner.run(command);checks.push(h.claims===0);h.session.queuedCount=0;await h.runner.run(command);await h.runner.run(command);checks.push(h.reloads===1&&h.claims===1);
  h=createHarness();command=h.setCommand('sync_sales');h.failAck=true;try{await h.runner.run(command)}catch{}const syncCalls=h.calls.length;h.failAck=false;await h.runner.recoverResults();await h.runner.run(command);checks.push(h.claims===1&&h.calls.length===syncCalls+1);
  h=createHarness();await h.runner.run(h.setCommand('lock_pos'));checks.push(h.session.locked===true);h=createHarness();h.session.settings.enable_till_lock=false;command=h.setCommand('lock_pos');await h.runner.run(command);checks.push((await h.journal.setting('remote-command:'+command.id)).remoteCommand.status==='failed');
  h=createHarness();await h.runner.run(h.setCommand('configure_printers'));checks.push(h.manager.configuration.receipt==='approved'&&h.calls.includes('configure'));
  h=createHarness();await h.runner.run(h.setCommand('reconnect_printer'));await h.runner.run(h.setCommand('refresh_printers'));checks.push(h.calls.filter(x=>x==='connect').length===2&&h.calls.includes('discover'));
  h=createHarness();await h.runner.run(h.setCommand('restart_pos',{profile:'Foreign'}));await h.runner.run(h.setCommand('restart_pos',{expires_at:1}));await h.runner.run(h.setCommand('arbitrary_shell'));checks.push(h.claims===0&&h.reloads===0);
  h=createHarness();command=h.setCommand('restart_pos');h.failAck=true;try{await h.runner.run(command)}catch{}checks.push(h.reloads===0);h.failAck=false;await h.runner.recoverResults();await h.runner.recoverResults();checks.push(h.reloads===1);
  return checks
 });assert.ok(result.every(Boolean),JSON.stringify(result));console.log('PASS remote action allowlist, idle/queued-sale/uncertain-print guards, restart once, authenticated lock, printer config, expiry/outlet rejection and durable acknowledgement without effect replay')
}finally{await browser.close();await server.close()}
