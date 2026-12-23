<template>
  <section class="warehouse-workspace">
    <header><h1>Warehouses</h1><p>Check stock locations in your outlet’s company, including disabled warehouses.</p></header>
    <div class="warehouse-filters"><label>Outlet<select v-model="profile" :disabled="busy"><option v-for="name in profiles" :key="name">{{ name }}</option></select></label><label>Find warehouse<input v-model="search" type="search" placeholder="Warehouse name" /></label><button :disabled="busy || !profile" @click="load">Refresh</button></div>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="loading" role="status">Loading warehouses…</p>
    <p v-if="data">{{ data.company }} · {{ visible.length }} locations</p>
    <p v-if="data && !visible.length">No warehouses match your search.</p>
    <article v-for="row in visible" :key="row.name" class="warehouse-card">
      <header><div><h2>{{ row.warehouse_name || row.name }}</h2><small>{{ row.name }}</small></div><span class="warehouse-status" :class="{disabled:row.disabled}">{{ row.disabled ? 'Disabled' : row.is_group ? 'Group' : 'Enabled' }}</span></header>
      <p v-if="row.parent_warehouse">Under {{ row.parent_warehouse }}</p>
      <div class="warehouse-actions"><button v-if="!row.is_group" :disabled="busy" @click="inspect(row)">Check stock</button><button v-if="data.can_manage && !row.is_group" :disabled="busy" @click="review(row)">{{ row.disabled ? 'Enable warehouse' : 'Disable warehouse' }}</button><span v-if="row.is_group">Groups are managed in ERPNext.</span></div>
    </article>
    <dialog ref="stockDialog" aria-labelledby="warehouse-stock-title"><header><h2 id="warehouse-stock-title">{{ selected?.warehouse_name || selected?.name }} stock</h2><button @click="stockDialog.close()">Close</button></header>
      <p>Posted warehouse quantities and cost. Open-shift sales may still be awaiting posting.</p><p v-if="stockError" role="alert">{{ stockError }}</p><p v-if="stockLoading" role="status">Loading stock…</p>
      <p v-if="stock && !stock.rows.length">No accessible stock records on this page.</p>
      <article v-for="item in stock?.rows || []" :key="item.item_code" class="warehouse-item"><img v-if="item.image" :src="item.image" alt="" /><div><h3>{{ item.item_name }}</h3><small>{{ item.item_code }}</small><dl><dt>Posted stock</dt><dd>{{ number(item.actual_qty) }} {{ item.uom }}</dd><dt>Reserved</dt><dd>{{ number(item.reserved_qty) }} {{ item.uom }}</dd><dt>Cost / {{ item.uom }}</dt><dd>{{ money(item.cost_rate) }}</dd><dt>Stock value</dt><dd>{{ money(item.stock_value) }}</dd></dl></div></article>
      <button v-if="stock?.has_more" :disabled="stockLoading" @click="loadStock(true)">More items</button>
    </dialog>
    <dialog ref="changeDialog" aria-labelledby="warehouse-change-title" @cancel="cancel"><h2 id="warehouse-change-title">{{ selected?.disabled ? 'Enable' : 'Disable' }} warehouse?</h2><p>{{ selected?.name }}</p><p v-if="!selected?.disabled">This removes the warehouse from new stock selections. Existing records are preserved. Move stock and resolve orders, reservations and POS outlet assignments first.</p><p v-else>The warehouse becomes available for new stock selections again.</p><p v-if="changeError" role="alert">{{ changeError }}</p><div class="warehouse-actions"><button :disabled="busy" @click="changeDialog.close()">Cancel</button><button :disabled="busy" @click="save">{{ busy ? 'Saving…' : selected?.disabled ? 'Confirm enable' : 'Confirm disable' }}</button></div></dialog>
  </section>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { inventoryCall } from './api'
const profiles=ref([]),profile=ref(''),search=ref(''),data=ref(null),loading=ref(false),busy=ref(false),error=ref(''),notice=ref('')
const selected=ref(null),stock=ref(null),stockLoading=ref(false),stockError=ref(''),stockDialog=ref(null),changeDialog=ref(null),changeError=ref('')
let request=0,stockRequest=0,active=true
const call=(method,args={},write=false)=>inventoryCall(method,{pos_profile:profile.value,...args},write,'inventory_warehouses')
const visible=computed(()=>(data.value?.rows||[]).filter(row=>(row.name+' '+row.warehouse_name).toLowerCase().includes(search.value.toLowerCase())))
const number=value=>Number(value||0).toLocaleString(undefined,{maximumFractionDigits:6})
const money=value=>value==null?'Not available':stock.value.currency+' '+Number(value).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:6})
async function load(){const id=++request;data.value=null;error.value='';if(!profile.value)return;loading.value=true;try{const result=await call('list_warehouses');if(active&&id===request)data.value=result}catch(e){if(active&&id===request)error.value=e.message}finally{if(id===request)loading.value=false}}
watch(profile,()=>{stockRequest++;stockDialog.value?.close();changeDialog.value?.close();notice.value='';load()})
function review(row){selected.value=row;changeError.value='';changeDialog.value.showModal()}
function cancel(event){if(busy.value)event.preventDefault()}
async function save(){if(busy.value)return;busy.value=true;changeError.value='';try{await call('set_disabled',{warehouse:selected.value.name,disabled:selected.value.disabled?0:1,expected_modified:selected.value.modified},true);notice.value='Warehouse '+(selected.value.disabled?'enabled.':'disabled.');changeDialog.value.close();await load()}catch(e){changeError.value=e.message}finally{busy.value=false}}
function inspect(row){selected.value=row;stock.value=null;stockError.value='';stockDialog.value.showModal();loadStock()}
async function loadStock(append=false){const id=++stockRequest;stockLoading.value=true;stockError.value='';try{const result=await call('warehouse_items',{warehouse:selected.value.name,start:append?stock.value.next_start:0});if(active&&id===stockRequest){if(append)result.rows=[...stock.value.rows,...result.rows];stock.value=result}}catch(e){if(active&&id===stockRequest)stockError.value=e.message}finally{if(id===stockRequest)stockLoading.value=false}}
onMounted(async()=>{try{const config=await inventoryCall('bootstrap');if(!active)return;profiles.value=config.profiles.map(p=>typeof p==='string'?p:p.name);profile.value=profiles.value[0]||''}catch(e){if(active)error.value=e.message}})
onBeforeUnmount(()=>{active=false;request++;stockRequest++})
</script>
<style scoped>
.warehouse-workspace{max-width:1000px;margin:auto;padding:24px}.warehouse-workspace h1{font-size:24px}.warehouse-workspace p,.warehouse-workspace small{color:var(--text-muted);line-height:1.6}.warehouse-filters{display:flex;gap:12px;align-items:end;flex-wrap:wrap}.warehouse-filters label{flex:1;min-width:180px}label{display:grid;gap:6px}input,select,button{font:inherit;min-height:44px;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--card-bg);color:var(--text);box-sizing:border-box;max-width:100%}button{cursor:pointer}button:disabled{opacity:.6;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid var(--brand);outline-offset:2px}.warehouse-card{background:var(--card-bg);border:1px solid var(--border);border-radius:16px;margin:14px 0;padding:20px}.warehouse-card header,dialog header{display:flex;gap:16px;align-items:start;justify-content:space-between}.warehouse-card h2{font-size:18px;margin:0 0 6px}.warehouse-status{background:var(--surface-2);border:1px solid var(--border);padding:6px 10px;border-radius:20px;font-size:12px;white-space:nowrap}.warehouse-status.disabled{color:var(--red)}.warehouse-actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:16px}.warehouse-actions button{color:var(--brand-dark);font-weight:600}dialog{background:var(--card-bg);color:var(--text);width:min(640px,calc(100vw - 32px));max-height:80dvh;overflow:auto;border:1px solid var(--border);border-radius:18px;padding:22px;box-sizing:border-box}dialog::backdrop{background:#142a2599}dialog h2{font-size:20px;margin:0}.warehouse-item{display:flex;gap:14px;border-top:1px solid var(--border);padding:18px 0}.warehouse-item>div{flex:1;min-width:0}.warehouse-item img{width:52px;height:52px;object-fit:contain}.warehouse-item h3{margin:0 0 4px;font-size:16px}.warehouse-item dl{display:grid;grid-template-columns:1fr auto;gap:8px;font-size:13px}.warehouse-item dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}@media(max-width:600px){.warehouse-workspace{padding:16px}.warehouse-card{padding:16px}.warehouse-filters{gap:8px}.warehouse-filters label{min-width:100%}.warehouse-card header{gap:8px}.warehouse-card small{overflow-wrap:anywhere}}
</style>
