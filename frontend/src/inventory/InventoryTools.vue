<template>
  <section class="inventory-tools">
    <header class="inventory-tools-heading"><div><h1>Items &amp; Stock tools</h1><p>Create and edit items, then manage prices, images and warehouse stock.</p></div><button class="btn btn-outline" :disabled="loading" @click="initialize">Refresh access</button></header>
    <label class="tools-outlet">Outlet<select v-model="profile" :disabled="loading"><option v-for="name in profiles" :key="name">{{ name }}</option></select></label>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="message" :role="messageError ? 'alert' : 'status'">{{ message }}</p><p v-if="loading" role="status">Loading item tools…</p>
    <template v-if="ready && !loading">
      <nav class="inventory-tool-tabs" aria-label="Item and stock tools"><button v-for="tab in tabs" :key="tab.id" :aria-current="tool === tab.id ? 'page' : undefined" @click="tool=tab.id"><Icon :name="tab.icon" />{{ tab.label }}</button></nav>
      <p v-if="session.offline" role="status">Reconnect before saving inventory changes. Your entries stay on this screen.</p>
      <ItemsView v-if="session.permissions.edit_items" v-show="tool === 'details' || tool === 'inventory'" :key="profile" :section="tool === 'inventory' ? 'inventory' : 'details'" :item-code="selectedItem" @options="options=$event">
        <template #item-tools="{item,disabled,controls}"><ItemCommercialSettings v-if="!item.has_variants" :key="item.item_code" :item-code="item.item_code" :disabled="disabled" @busy="controls.busy" /></template>
      </ItemsView>
      <ItemVariants v-if="visited.has('variants') && session.permissions.edit_items" v-show="tool === 'variants'" :editor-options="options" @open="openItem" />
      <StockExpiry v-if="visited.has('expiry') && session.permissions.edit_items && options.can_view_stock" v-show="tool === 'expiry'" />
      <StockCountView v-if="visited.has('count') && session.permissions.stock_count" v-show="tool === 'count'" />
      <p v-if="!tabs.length">Your account has no item or stock editing tools.</p>
    </template>
  </section>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, provide, reactive, ref, watch } from 'vue'
import { ITEM_WORKSPACE } from '../itemWorkspaceContext'
import { setCurrency } from '../format'
import { notifyCatalogChanged } from '../catalogSync'
import Icon from '../components/Icon.vue'
import ItemsView from '../views/ItemsView.vue'
import ItemVariants from '../components/ItemVariants.vue'
import StockExpiry from '../components/StockExpiry.vue'
import StockCountView from '../views/StockCountView.vue'
import ItemCommercialSettings from './ItemCommercialSettings.vue'
import { inventoryCall } from './api'
const profiles=ref([]),profile=ref(''),options=ref({}),tool=ref('details'),selectedItem=ref(''),ready=ref(false),loading=ref(false),error=ref(''),message=ref(''),messageError=ref(false)
const visited=ref(new Set())
watch(tool,value=>visited.value.add(value),{immediate:true})
let active=true,request=0
const session=reactive({posProfile:'',user:'',userFullname:'',permissions:{},priceList:'',offline:!navigator.onLine,notify(text,isError=false){message.value=text;messageError.value=isError}})
// Shared item editors need change notifications, not a selling catalogue,
// IndexedDB snapshot, register, customer data or an offline sale queue.
const catalog=reactive({liveRevision:0,liveError:'',liveLastSync:0,async fetch(){},cacheFullCatalog(){},applyLiveUpdate(){return{pricesChanged:false}},signalChange(){this.liveRevision++;notifyCatalogChanged()}})
provide(ITEM_WORKSPACE,{session,catalog,cart:reactive({lines:[],async reprice(){}})})
const tabs=computed(()=>[
  ...(session.permissions.edit_items?[{id:'details',label:'Items & prices',icon:'package'},{id:'variants',label:'Variants',icon:'grid'}]:[]),
  ...(session.permissions.edit_items&&options.value.can_view_stock?[{id:'inventory',label:'Stock & transfers',icon:'exchange'},{id:'expiry',label:'Expiry',icon:'clock'}]:[]),
  ...(session.permissions.stock_count?[{id:'count',label:'Stock count',icon:'barcode'}]:[]),
])
watch(tabs,value=>{if(!value.some(tab=>tab.id===tool.value))tool.value=value[0]?.id||''})
function openItem(code){selectedItem.value=code;tool.value='details'}
async function initialize(){
  const id=++request;loading.value=true;ready.value=false;error.value='';options.value={};selectedItem.value='';session.permissions={};session.posProfile=''
  if(!profile.value){loading.value=false;return}
  try{const result=await inventoryCall('workspace',{pos_profile:profile.value});if(!active||id!==request)return;session.user=result.user;session.permissions=result.permissions;session.priceList=result.price_list;session.posProfile=profile.value;setCurrency(result.currency);ready.value=true}catch(e){if(active&&id===request)error.value=e.message}finally{if(id===request)loading.value=false}
}
watch(profile,initialize)
function connectivity(){session.offline=!navigator.onLine}
onMounted(async()=>{window.addEventListener('online',connectivity);window.addEventListener('offline',connectivity);try{const config=await inventoryCall('bootstrap');if(!active)return;profiles.value=config.profiles.map(p=>typeof p==='string'?p:p.name);profile.value=profiles.value[0]||''}catch(e){if(active)error.value=e.message}})
onBeforeUnmount(()=>{active=false;request++;window.removeEventListener('online',connectivity);window.removeEventListener('offline',connectivity)})
</script>
<style scoped>
.inventory-tools{padding:24px;max-width:1500px;margin:auto;--radius:12px;--border-subtle:var(--border);--shadow:0 4px 16px #142e2010}.inventory-tools-heading{display:flex;align-items:start;justify-content:space-between;gap:16px;flex-wrap:wrap}.inventory-tools-heading h1{font-size:24px;margin-bottom:10px}.inventory-tools-heading p{color:var(--text-muted);line-height:1.6}.tools-outlet{display:grid;gap:6px;max-width:400px;margin:12px 0 20px}.inventory-tool-tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px}.inventory-tool-tabs button{display:flex;align-items:center;gap:8px;background:var(--card-bg);border:1px solid var(--border);border-radius:12px;padding:12px;min-height:44px;color:var(--text);font:inherit}.inventory-tool-tabs [aria-current=page]{background:var(--brand);color:var(--on-brand)}.inventory-tools :deep(input),.inventory-tools :deep(select),.inventory-tools :deep(textarea){font:inherit;color:var(--text);background:var(--input-bg);border:1px solid var(--border);border-radius:8px;padding:10px;min-height:44px;max-width:100%;box-sizing:border-box}.inventory-tools :deep(.btn){display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:44px;padding:10px 14px;border-radius:10px;border:1px solid var(--border);font:inherit;color:var(--text);background:var(--card-bg);cursor:pointer;text-decoration:none}.inventory-tools :deep(.btn-primary){background:var(--brand);color:var(--on-brand);border-color:var(--brand-dark)}.inventory-tools :deep(.card){background:var(--card-bg);border:1px solid var(--border);border-radius:14px}.inventory-tools :deep(button:disabled){opacity:.55;cursor:default}.inventory-tools :deep(.muted){color:var(--text-muted)}.inventory-tools :deep(.items-page){overflow:visible;max-height:none}.inventory-tools :deep(.item-results){max-height:55dvh}.inventory-tools :deep(.edit-item){overflow:visible}.inventory-tools :deep(.row){display:flex;align-items:center;gap:10px}.inventory-tools :deep(.num){text-align:right;font-variant-numeric:tabular-nums}.inventory-tools :deep(.empty){color:var(--text-muted)}@media(max-width:700px){.inventory-tools{padding:16px}.inventory-tool-tabs{display:grid;grid-template-columns:1fr 1fr;gap:6px}.inventory-tool-tabs button{font-size:12px;padding:10px}.inventory-tools :deep(.items-page){display:flex;flex-direction:column;gap:16px}.inventory-tools :deep(.items-card){width:100%;max-width:100%}.inventory-tools :deep(.item-results){max-height:42dvh}}
</style>
