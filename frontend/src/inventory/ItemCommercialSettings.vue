<template>
  <section class="commercial-settings" aria-label="Buying price and automatic discounts">
    <h3>Buying price &amp; automatic discounts</h3><p v-if="disabled">Save or reload your item changes before editing these settings.</p>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="success" role="status">{{ success }}</p><p v-if="loading">Loading prices and discounts…</p>
    <fieldset v-if="data" :disabled="disabled || busy || session.offline">
      <form @submit.prevent="savePrice"><h4>Buying price</h4><p>This is a standing buying-list price per stock unit. Shared lists affect every outlet that uses them. It does not change posted warehouse cost or past purchases.</p>
        <label>Buying price list<select v-model="priceList" @change="load"><option v-for="list in data.price_lists" :key="list.name" :value="list.name">{{ list.name }} · {{ list.currency }}</option></select></label>
        <label>Buying price / {{ data.uom }}<input v-model="rate" type="number" min="0" step="any" required /></label>
        <button v-if="data.can_save_price && data.price_list" class="btn btn-primary">Save buying price</button><p v-else>No accessible buying list or item-price editing permission.</p>
      </form>
      <section><h4>Automatic item discounts</h4><p>New rules apply to this item, this outlet and all customers, without a coupon. Existing promotion priorities still apply; reconnect tills to refresh rules.</p>
        <article v-for="rule in data.rules" :key="rule.name" class="commercial-rule"><strong>{{ rule.title }}</strong><span>{{ rule.discount_type }} {{ rule.discount_value }} · {{ rule.status }}</span><small>{{ rule.start_date || 'Any start date' }} → {{ rule.end_date || 'No end date' }}</small><button v-if="rule.can_edit" type="button" class="btn btn-outline" @click="toggle(rule)">{{ rule.status === 'Active' ? 'Disable discount' : 'Enable discount' }}</button></article>
        <p v-if="!data.rules.length">No simple outlet-only item discounts found. Broader rules remain in Settings → Promotions.</p>
        <form v-if="data.can_create_discount" @submit.prevent="addDiscount"><h4>Add automatic discount</h4>
          <label>Discount title<input v-model.trim="discount.title" maxlength="140" required /></label><label>Discount type<select v-model="discount.type"><option>Percentage</option><option>Amount</option><option>Fixed Price</option></select></label>
          <label>Discount value<input v-model="discount.value" type="number" min="0.000001" :max="discount.type === 'Percentage' ? 100 : undefined" step="any" required /></label><small>Amount and Fixed Price use the sale currency through the existing promotion engine.</small>
          <div class="commercial-dates"><label>Start date<input v-model="discount.start" type="date" /></label><label>End date<input v-model="discount.end" type="date" :min="discount.start || undefined" /></label></div>
          <button class="btn btn-primary">Create automatic discount</button>
        </form>
      </section>
    </fieldset>
  </section>
</template>
<script setup>
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useSessionStore } from '../itemWorkspaceContext'
import { inventoryCall } from './api'
const props=defineProps({itemCode:String,disabled:Boolean}),emit=defineEmits(['busy'])
const session=useSessionStore(),data=ref(null),priceList=ref(''),rate=ref(''),loading=ref(false),busy=ref(false),error=ref(''),success=ref('')
const discount=reactive({title:'',type:'Percentage',value:10,start:'',end:''})
let request=0,active=true
const call=(method,args={},write=false)=>inventoryCall(method,{pos_profile:session.posProfile,item_code:props.itemCode,...args},write,'inventory_item_tools')
async function load(){const id=++request;loading.value=true;error.value='';data.value=null;try{const result=await call('commercial',{price_list:priceList.value});if(active&&id===request){data.value=result;priceList.value=result.price_list;rate.value=result.rate??''}}catch(e){if(active&&id===request)error.value=e.message}finally{if(id===request)loading.value=false}}
async function mutate(method,args,message){if(busy.value||props.disabled||session.offline)return;busy.value=true;emit('busy',true);error.value='';success.value='';const id=request;try{await call(method,args,true);if(active&&id===request){success.value=message;await load()}}catch(e){if(active&&id===request)error.value=e.message+' Refresh to check the result before retrying.'}finally{busy.value=false;emit('busy',false)}}
const savePrice=()=>mutate('save_buying_price',{price_list:priceList.value,rate:rate.value,expected_modified:data.value.modified},'Buying price saved.')
const addDiscount=()=>mutate('add_discount',{title:discount.title,discount_type:discount.type,discount_value:discount.value,start_date:discount.start,end_date:discount.end},'Automatic discount created.')
const toggle=rule=>mutate('set_discount_status',{name:rule.name,status:rule.status==='Active'?'Inactive':'Active',expected_modified:rule.modified},'Discount status updated.')
watch(()=>[props.itemCode,session.posProfile],()=>{priceList.value='';success.value='';discount.title='';load()},{immediate:true})
onBeforeUnmount(()=>{active=false;request++;emit('busy',false)})
</script>
<style scoped>
.commercial-settings{padding-top:20px;margin-top:20px;border-top:1px solid var(--border)}.commercial-settings p,.commercial-settings small{font-size:13px;color:var(--text-muted);line-height:1.7}.commercial-settings fieldset{border:0;padding:0;min-width:0;display:grid;gap:24px}.commercial-settings form{display:grid;gap:12px}.commercial-settings label{display:grid;gap:6px}.commercial-settings h4{margin:0}.commercial-settings input,.commercial-settings select{width:100%;min-width:0}.commercial-dates{display:grid;grid-template-columns:1fr 1fr;gap:10px}.commercial-rule{display:grid;gap:8px;padding:14px;border:1px solid var(--border);border-radius:12px;margin:12px 0}.commercial-rule span{font-size:13px}.commercial-rule button{justify-self:start}@media(max-width:500px){.commercial-dates{grid-template-columns:1fr}}
</style>
