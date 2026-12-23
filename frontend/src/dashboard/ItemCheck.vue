<template>
  <section class="item-check" aria-label="Item check">
    <p class="item-check-intro">Search an item name, code or barcode to check today's selling price and stock cost.</p>
    <form class="item-check-search" @submit.prevent="lookup()">
      <label>Item name, code or barcode<input ref="searchInput" v-model="query" type="search" autocomplete="off" maxlength="140" placeholder="Type a name or scan a barcode" /></label>
      <button class="primary-button" :disabled="loading || query.trim().length < 2">{{ loading ? 'Checking…' : 'Check item' }}</button>
      <button type="button" class="secondary-button" @click="openCamera">Scan barcode</button>
    </form>
    <details v-if="result" class="item-check-options"><summary>Warehouse &amp; price list<span v-if="result.price_list"> · {{ result.price_list }}</span></summary>
    <div class="item-check-filters">
      <label>Warehouse<select aria-label="Warehouse" v-model="warehouse" @change="lookup()"><option value="">All accessible warehouses</option><option v-for="name in result.warehouses" :key="name">{{ name }}</option></select></label>
      <label>Selling price list<select aria-label="Selling price list" v-model="priceList" @change="lookup()"><option value="">{{ result.price_list ? 'Default: '+result.price_list : 'Choose a price list' }}</option><option v-for="name in result.price_lists" :key="name">{{ name }}</option></select></label>
    </div>
    </details>
    <p v-if="error" class="notice error-notice" role="alert">{{ error }}</p>
    <p v-if="loading" role="status">Checking current item prices and stock…</p>
    <template v-if="result">
      <p v-if="!result.can_see_cost" class="panel-note">Cost access is required to view warehouse cost. Selling prices remain available where permitted.</p>
      <details class="item-check-basis"><summary>Price and cost basis</summary><p class="panel-note">{{ result.note }}</p></details>
      <p v-if="checked && !result.items.length && !loading" class="empty-state">No accessible items match this name, code or barcode.</p>
      <article v-for="item in result.items" :key="item.item_code" class="item-check-card">
        <header><img v-if="item.image" :src="item.image" alt="" /><div><h2>{{ item.item_name }}</h2><span>{{ item.item_code }} · {{ item.uom }}</span></div></header>
        <div class="item-selling"><span>Selling / {{ item.uom }}</span><strong>{{ price(item.selling_price) }}</strong><small>{{ result.price_list || 'No price list selected' }} · {{ result.currency }}</small></div>
        <p v-if="!item.stock_item" class="panel-note">Stock is not tracked for this item.</p>
        <p v-else-if="!item.warehouses.length" class="panel-note">No accessible warehouse is available in this scope.</p>
        <dl v-for="position in item.warehouses" :key="position.warehouse" class="item-stock-position"><dt class="item-warehouse">{{ position.warehouse }}</dt><dd class="item-warehouse"></dd><dt>Available now</dt><dd>{{ quantity(position.available_qty) }} {{ item.uom }}</dd><template v-if="result.can_see_cost"><dt>Stock cost / {{ item.uom }}</dt><dd>{{ price(position.cost_rate) }}<small v-if="position.cost_rate === 0"> · unvalued</small></dd></template></dl>
      <slot name="actions" :item="item" />
      </article>
      <button v-if="result.has_more" class="secondary-button" :disabled="loading" @click="lookup(true)">Load more items</button>
    </template>
    <dialog ref="cameraDialog" class="item-camera" aria-label="Scan item barcode" @cancel.prevent="stopCamera">
      <header><h2>Scan item barcode</h2><button type="button" class="secondary-button" @click="stopCamera">Close scanner</button></header>
      <video ref="video" autoplay playsinline muted></video>
      <p v-if="cameraError" role="alert">{{ cameraError }}</p><p v-else>Point the camera at the barcode. You can also close this and type it or use a connected scanner.</p>
    </dialog>
  </section>
</template>

<script setup>
import { ref, watch, onBeforeUnmount, nextTick } from 'vue'

const props = defineProps({ scope:String, revision:Number, endpoint: { type:String, default: 'esafepos.api.dashboard.item_check' } })
const query = ref(''), warehouse = ref(''), priceList = ref(''), result = ref(null), loading = ref(false), error = ref(''), checked = ref(false), searchInput = ref(null)
let controller, request = 0, active = true, lastSignature = ''
const price = value => value == null ? 'Not available' : result.value.currency+' '+Number(value).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:6})
const quantity = value => Number(value || 0).toLocaleString(undefined,{maximumFractionDigits:6})
async function lookup(append = false) {
  const term = query.value.trim(), id = ++request, signature = JSON.stringify([props.scope,query.value,warehouse.value,priceList.value])
  append = append && signature === lastSignature
  controller?.abort(); controller = new AbortController()
  error.value = ''; loading.value = false; if (!append) result.value = null
  if (term && term.length < 2) { error.value = 'Enter at least two characters or scan a barcode.'; return }
  loading.value = true
  const currentController = controller
  const timer = setTimeout(()=>currentController.abort(),30000)
  const params = {search:term,warehouse:warehouse.value,price_list:priceList.value,start:append ? result.value?.next_start || 0 : 0}
  if (props.scope?.startsWith('profile:')) params.pos_profile = props.scope.slice(8)
  else params.company = props.scope?.slice(8) || ''
  try {
    const response = await fetch('/api/method/'+props.endpoint+'?'+new URLSearchParams(params), {credentials:'same-origin',cache:'no-store',signal:controller.signal})
    if (response.status === 401) throw new Error('Your session has expired. Sign in again.')
    if (response.status === 403) throw new Error('Your account cannot check items in this scope.')
    const body = await response.json()
    if (!response.ok || !body.message || body.exc) throw new Error('Item check is unavailable. Try again or choose another warehouse or price list.')
    if (!active || id !== request) return
    if (append && result.value) body.message.items = [...result.value.items,...body.message.items]
    lastSignature = signature; result.value = body.message; checked.value = Boolean(term)
  } catch (e) { if (active && id === request) { result.value = null; error.value = navigator.onLine === false ? 'Connect to check current prices and stock.' : e.name === 'AbortError' ? 'The item check timed out. Try again.' : e.message } }
  finally { clearTimeout(timer); if (id === request) loading.value = false }
}
watch(()=>props.scope,()=>{ warehouse.value='';priceList.value='';stopCamera() })
watch(()=>[props.scope,props.revision],()=>lookup(),{immediate:true})
const cameraDialog = ref(null), video = ref(null), cameraError = ref('')
let stream, frame, cameraRequest = 0
function stopCamera() { cameraRequest++;cancelAnimationFrame(frame);stream?.getTracks().forEach(track=>track.stop());stream=null;if(video.value)video.value.srcObject=null;cameraDialog.value?.close() }
async function openCamera() {
  stopCamera();const id=++cameraRequest;cameraError.value='';cameraDialog.value.showModal()
  try {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.BarcodeDetector) throw new Error('Camera scanning is unavailable here. Type the barcode or use a connected scanner.')
    const formats=(await BarcodeDetector.getSupportedFormats()).filter(value=>['ean_13','ean_8','code_128','code_39','upc_a','upc_e','itf'].includes(value))
    if (!formats.length) throw new Error('This browser cannot scan product barcodes. Type the code or use a connected scanner.')
    if(id!==cameraRequest || !active)return
    const detector=new BarcodeDetector({formats}), acquired=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false})
    if(id!==cameraRequest || !active){acquired.getTracks().forEach(track=>track.stop());return}
    stream=acquired;await nextTick();video.value.srcObject=stream;await video.value.play()
    let last=0
    const scan=async time=>{
      if(id!==cameraRequest || !active)return
      if(time-last>250 && video.value.readyState>=2){last=time;const codes=await detector.detect(video.value);if(id!==cameraRequest)return;if(codes[0]?.rawValue){query.value=codes[0].rawValue.trim().slice(0,140);stopCamera();await lookup();return}}
      frame=requestAnimationFrame(time=>scan(time).catch(e=>{cameraError.value=e.message;stream?.getTracks().forEach(track=>track.stop())}))
    }
    frame=requestAnimationFrame(time=>scan(time).catch(e=>{cameraError.value=e.message;stream?.getTracks().forEach(track=>track.stop())}))
  } catch(e) { if(id===cameraRequest){stream?.getTracks().forEach(track=>track.stop());stream=null;cameraError.value=e.name==='NotAllowedError'?'Camera permission was denied. Type the code or use a connected scanner.':e.message} }
}
function visibility(){if(document.hidden)stopCamera()}
document.addEventListener('visibilitychange',visibility)
onBeforeUnmount(()=>{active=false;request++;controller?.abort();stopCamera();document.removeEventListener('visibilitychange',visibility)})
</script>

<style scoped>
.item-check{--border:var(--line);--surface:var(--card-bg);--bg:var(--surface-2)}.item-check-options summary,.item-check-basis summary{min-height:40px;padding:10px 0;cursor:pointer;font-size:13px;color:var(--blue)}.item-check-intro,.panel-note{font-size:13px;color:var(--muted);line-height:1.6}.item-check-search{display:flex;gap:10px;align-items:end;flex-wrap:wrap}.item-check-search label{flex:1 1 260px}.item-check label{display:grid;gap:6px;font-size:13px}.item-check input,.item-check select{width:100%;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--text);font:inherit;min-height:44px}.item-check-filters{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0}.item-check-card{background:var(--surface);border:1px solid var(--border);border-radius:16px;padding:16px;margin:14px 0}.item-check-card header{display:flex;gap:12px;align-items:center}.item-check-card header img{width:60px;height:60px;object-fit:contain;border-radius:8px}.item-check-card h2{font-size:17px;margin:0 0 5px}.item-check-card header span{font-size:12px;color:var(--muted)}.item-selling{display:grid;gap:5px;margin:14px 0;padding:12px;background:var(--bg);border-radius:10px}.item-selling strong{font-size:23px;font-variant-numeric:tabular-nums}.item-selling small{color:var(--muted)}.item-stock-position{display:grid;grid-template-columns:1fr auto;gap:8px;font-size:13px;padding-top:12px;border-top:1px solid var(--border)}.item-stock-position dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;font-weight:600}.item-warehouse{font-weight:700}.item-camera{width:min(560px,calc(100vw - 24px));border:1px solid var(--border);border-radius:16px;padding:16px;background:var(--surface);color:var(--text)}.item-camera::backdrop{background:#0009}.item-camera header{display:flex;justify-content:space-between;align-items:center;gap:8px}.item-camera h2{font-size:18px}.item-camera video{width:100%;max-height:55vh;background:#111;border-radius:10px}.item-camera p{line-height:1.6}@media(max-width:520px){.item-check-search .primary-button,.item-check-search .secondary-button{flex:1}.item-check-filters{grid-template-columns:1fr}.item-check-card{padding:14px}.item-stock-position{grid-template-columns:minmax(0,1fr) auto}}
</style>
