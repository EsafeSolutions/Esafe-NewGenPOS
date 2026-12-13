import assert from 'node:assert/strict'
import { runFullSync } from './src/fullSync.js'
function fixture() {
 const calls=[]
 const session={user:'Cashier',posProfile:'Till',offline:true,queuedCount:0,syncing:false,async flushQueue(){calls.push('send')},async refreshForSync(){calls.push('settings')},async refreshQueueCount(){calls.push('queue')}}
 const catalog={async cacheFullCatalog(options){assert.equal(options.strict,true);calls.push('catalog');return true},async cacheCustomers(options){assert.equal(options.strict,true);calls.push('customers');return true},async fetch(append,options){assert.equal(append,false);assert.equal(options.strict,true);calls.push('visible')}}
 return {calls,session,catalog,ping:async()=>({ok:true,user:'Cashier'})}
}
let f=fixture();assert.deepEqual(await runFullSync(f),{remaining:0,refused:0});assert.deepEqual(f.calls,['send','settings','catalog','customers','visible','queue'])
f=fixture();f.session.queuedCount=2;f.session.refusedCount=1;assert.deepEqual(await runFullSync(f),{remaining:2,refused:1})
f=fixture();f.ping=async()=>({ok:true,user:'Guest'});await assert.rejects(runFullSync(f),/Sign in/);assert.deepEqual(f.calls,[])
f=fixture();f.ping=async()=>{throw new Error('Offline')};await assert.rejects(runFullSync(f),/Offline/);assert.deepEqual(f.calls,[])
f=fixture();f.catalog.cacheFullCatalog=async()=>{throw new Error('Cache failed')};await assert.rejects(runFullSync(f),/Cache failed/);assert.ok(!f.calls.includes('customers'))
f=fixture();f.catalog.cacheCustomers=async()=>false;await assert.rejects(runFullSync(f),/customer cache/)
f=fixture();f.session.flushQueue=async()=>{f.session.posProfile='Other'};await assert.rejects(runFullSync(f),/outlet changed/)
f=fixture();f.session.flushQueue=async()=>{f.session.syncing=true};await assert.rejects(runFullSync(f),/Another upload/)
f=fixture();f.catalog.fetch=async()=>{throw new Error('Read refused')};await assert.rejects(runFullSync(f),/Read refused/)
f=fixture();f.prepareOffline=async()=>{throw new Error('Offline files missing')};await assert.rejects(runFullSync(f),/Offline files missing/);assert.ok(!f.calls.includes('queue'))
console.log('Full sync checks passed: order, strict cache failures, refused queue, connection/auth failure, scope changes and concurrent upload.')
