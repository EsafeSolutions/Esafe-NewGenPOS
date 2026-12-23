<template>
  <section class="inventory-items">
    <h1>Items &amp; quantities</h1>
    <label>Outlet<select v-model="profile" :disabled="busy"><option v-for="p in profiles" :key="p.name" :value="p.name">{{ p.name }}</option></select></label>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="success" role="status">{{ success }}</p>
    <ItemCheck v-if="profile" :scope="'profile:'+profile" :revision="revision" endpoint="esafepos.api.inventory_dashboard.item_check">
      <template #actions="{item}"><button v-if="item.stock_item" class="inventory-action" :disabled="busy" @click="open(item)">Manage quantity</button></template>
    </ItemCheck>
    <dialog ref="dialog" @cancel="cancel"><form v-if="snapshot" @submit.prevent="save">
      <h2>{{ selected.item_name }}</h2><p>Update posted stock through a Stock Reconciliation. Open-shift sales are shown separately in item availability.</p>
      <label>Warehouse<select v-model="warehouse" :disabled="busy"><option v-for="r in snapshot.rows" :key="r.warehouse">{{ r.warehouse }}</option></select></label>
      <p>Current posted quantity: <strong>{{ current?.actual_qty }} {{ snapshot.stock_uom }}</strong></p>
      <template v-if="snapshot.can_adjust">
        <label>Quantity to add<input v-model.number="addition" type="number" min="0.000001" step="any" required :disabled="busy" /></label>
        <p>New posted quantity: <strong>{{ newQuantity }} {{ snapshot.stock_uom }}</strong></p>
        <label>Valuation rate (optional)<input v-model="rate" type="number" min="0.000001" step="any" :disabled="busy" /></label>
        <small>Leave blank to use native valuation. New or unvalued stock may require a rate.</small>
        <label>Reason<textarea v-model="reason" maxlength="500" required :disabled="busy"></textarea></label>
      </template><p v-else>Your account cannot adjust this item. Serial and batch stock must be managed in ERPNext.</p>
      <p v-if="saveError" role="alert">{{ saveError }}</p>
      <div class="quantity-actions"><button type="button" :disabled="busy" @click="dialog.close()">Cancel</button><button v-if="snapshot.can_adjust" :disabled="busy || !current || !Number.isFinite(newQuantity) || newQuantity < 0">{{ busy ? 'Saving…' : 'Confirm quantity addition' }}</button></div>
    </form></dialog>
  </section>
</template>
<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import ItemCheck from '../dashboard/ItemCheck.vue'
import { inventoryCall } from './api'
const profiles=ref([]),profile=ref(''),revision=ref(0),error=ref(''),success=ref(''),busy=ref(false),dialog=ref(null)
const snapshot=ref(null),selected=ref(null),warehouse=ref(''),addition=ref(1),reason=ref(''),rate=ref(''),saveError=ref('')
const current=computed(()=>snapshot.value?.rows.find(r=>r.warehouse===warehouse.value))
const newQuantity=computed(()=>Number(current.value?.actual_qty)+Number(addition.value))
watch(profile,()=>{snapshot.value=null;dialog.value?.close();success.value=''})
function cancel(event){if(busy.value)event.preventDefault()}
async function open(item){
  if(busy.value)return
  busy.value=true;error.value='';success.value=''
  try{const stock=await inventoryCall('item_stock',{pos_profile:profile.value,item_code:item.item_code});selected.value=item;snapshot.value=stock;warehouse.value=stock.rows[0]?.warehouse||'';addition.value=1;reason.value='';rate.value='';saveError.value='';dialog.value.showModal()}catch(e){error.value=e.message}finally{busy.value=false}
}
async function save(){
  if(busy.value || !current.value || !Number.isFinite(Number(addition.value)) || Number(addition.value)<=0 || newQuantity.value<0)return
  busy.value=true;saveError.value=''
  try{const result=await inventoryCall('set_item_quantity',{pos_profile:profile.value,item_code:selected.value.item_code,warehouse:warehouse.value,qty:newQuantity.value,expected_qty:current.value.actual_qty,reason:reason.value,valuation_rate:rate.value||null},true);success.value='Quantity updated: '+result.name;dialog.value.close();snapshot.value=null;revision.value++}catch(e){saveError.value=e.message+' Close and reopen this item to refresh stock before trying again.'}finally{busy.value=false}
}
onMounted(async()=>{try{const config=await inventoryCall('bootstrap');profiles.value=config.profiles.map(p=>typeof p==='string'?{name:p}:p);profile.value=profiles.value[0]?.name||'';if(!profile.value)error.value='No accessible outlets are available.'}catch(e){error.value=e.message}})
</script>
<style scoped>
.inventory-items{padding:24px;max-width:1000px;margin:auto;--line:var(--border);--muted:var(--text-muted);--blue:var(--brand-dark)}h1{font-size:24px}label{display:grid;gap:6px;margin:12px 0}input,select,textarea,button{font:inherit;color:var(--text);border:1px solid var(--border);border-radius:8px;background:var(--card-bg);padding:12px;box-sizing:border-box;min-height:44px}button{cursor:pointer}button:disabled{opacity:.6;cursor:default}.inventory-action{color:var(--brand-dark);font-weight:600}dialog{width:min(520px,calc(100vw - 32px));max-height:85vh;overflow:auto;background:var(--card-bg);color:var(--text);border:1px solid var(--border);border-radius:16px;padding:24px}dialog::backdrop{background:#10252388}.quantity-actions{display:flex;gap:12px;justify-content:end;margin-top:20px}.quantity-actions button:last-child{background:var(--brand);color:var(--on-brand)}p,small{line-height:1.6}input:focus-visible,button:focus-visible,select:focus-visible{outline:3px solid var(--brand);outline-offset:2px}:deep(.primary-button),:deep(.secondary-button){font:inherit;min-height:44px;padding:12px;border:1px solid var(--border);border-radius:8px;background:var(--card-bg);color:var(--text);cursor:pointer}:deep(.primary-button){background:var(--brand);color:var(--on-brand)}@media(max-width:600px){.inventory-items{padding:16px}.quantity-actions{flex-wrap:wrap}}
</style>
