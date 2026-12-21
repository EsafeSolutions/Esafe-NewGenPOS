<template>
  <Teleport to="body">
    <div class="b2b-dialog-backdrop" @keydown.esc="close">
      <section ref="dialog" class="b2b-dialog b2b-return-dialog" role="dialog" aria-modal="true" :aria-label="t('Return invoice items')" tabindex="-1" @keydown.tab="trapFocus">
        <header class="b2b-section-heading"><div><h2>{{ t('Return invoice items') }}</h2><p>{{ invoice.name }} · {{ invoice.customer_name }}</p></div><button class="b2b-icon-button" :disabled="busy" :aria-label="t('Close return')" @click="close"><Icon name="close" /></button></header>
        <p v-if="error" class="b2b-error" role="alert">{{ error }}</p>
        <ProcessingProgress v-if="loading" :label="t('')" />
        <template v-else-if="saved">
          <h3>{{ saved.name }}</h3>
          <p class="b2b-return-total">{{ t('Credit amount') }} <strong>{{ money(Math.abs(saved.payable_total ?? saved.grand_total), saved.currency) }}</strong></p>
          <p class="b2b-notice" role="status">{{ t(saved.docstatus === 1 ? 'Credit note submitted. This amount is available for this customer’s next payment. Unused credit stays on their account.' : 'Credit note produced as a draft. Submit it to make this amount available for this customer’s next payment.') }}</p>
          <div class="b2b-inline-actions">
            <button v-if="saved.docstatus === 0 && canSubmit" class="btn btn-primary" :disabled="busy || offline" @click="submit"><Icon name="check" /> {{ t('Submit') }}</button>
            <button v-if="saved.docstatus === 1 && canPay" class="btn btn-primary" :disabled="busy || offline" @click="emit('pay', saved)">{{ t('Use credit note') }}</button>
            <button class="btn btn-outline" :disabled="busy" @click="close">{{ t(saved.docstatus === 1 ? 'Done' : 'Review saved draft') }}</button>
          </div>
        </template>
        <template v-else-if="info">
          <B2BHowTo :context="review ? 'return-review' : 'return-select'" expanded />
          <template v-if="!review">
            <div class="b2b-table-wrap"><table><thead><tr><th>{{ t('Item') }}</th><th>{{ t('Invoiced') }}</th><th>{{ t('Remaining') }}</th><th>{{ t('Return quantity') }}</th></tr></thead><tbody><tr v-for="row in info.items" :key="row.name"><td><b>{{ row.item_name }}</b><small>{{ row.item_code }} · {{ row.uom }}</small><small>{{ t('Original rate') }}: {{ money(row.rate, info.currency) }}</small><template v-if="row.has_serial_no && quantities[row.name] > 0"><label>{{ t('Returned serial numbers') }}<textarea v-model="serials[row.name]" rows="2" :aria-label="`${t('Returned serial numbers')} ${row.name}`" :placeholder="t('One serial number per line')" /></label></template><label v-if="row.has_batch_no && quantities[row.name] > 0">{{ t('Batch') }}<input v-model="batches[row.name]" :aria-label="`${t('Batch')} ${row.name}`" /></label></td><td>{{ row.qty }}</td><td>{{ row.remaining }}</td><td><input v-model.number="quantities[row.name]" type="number" min="0" :max="row.remaining" step="any" inputmode="decimal" :disabled="!row.remaining || busy" :aria-label="`${t('Return quantity')} ${row.name}`" /></td></tr></tbody></table></div>
            <div class="b2b-fields"><label>{{ t('Return date') }}<input v-model="postingDate" type="date" :max="info.today" :min="invoice.posting_date" /></label><label>{{ t('Return reason') }}<input v-model="reason" maxlength="1000" /></label><label class="b2b-wide">{{ t('Approved Return request (if required)') }}<input v-model="approval" :placeholder="t('Approved request reference')" /></label></div>
            <p class="b2b-notice">{{ t(info.update_stock ? 'Submission will receive returned stock into the original invoice warehouse.' : 'This is a financial credit note. Use a Delivery Note return in ERPNext to receive separately delivered goods.') }}</p>
            <button class="btn btn-primary" :disabled="busy || offline || !selected.length || !reason.trim() || invalidQuantity" @click="preview">{{ t('Review credit') }}</button>
          </template>
          <template v-else>
            <p class="b2b-notice">{{ t('The credit will stay available on this customer account until allocated. No cash refund is posted.') }}</p>
            <div class="b2b-table-wrap"><table><thead><tr><th>{{ t('Item') }}</th><th>{{ t('Return quantity') }}</th><th>{{ t('Discounted rate') }}</th><th>{{ t('Credit amount') }}</th></tr></thead><tbody><tr v-for="(row,index) in review.items" :key="index"><td>{{ row.item_name }}</td><td>{{ Math.abs(row.qty) }} {{ row.uom }}</td><td>{{ money(row.rate,review.currency) }}</td><td>{{ money(Math.abs(row.amount),review.currency) }}</td></tr></tbody></table></div>
            <p class="b2b-return-total">{{ t('Credit including taxes and rounding') }} <strong>{{ money(Math.abs(review.payable_total ?? review.grand_total), review.currency) }}</strong></p>
            <div class="b2b-inline-actions"><button class="btn btn-outline" :disabled="busy" @click="review = null">{{ t('Back to items') }}</button><button class="btn btn-primary" :disabled="busy || offline" @click="save">{{ t('Save credit note draft') }}</button></div>
          </template>
        </template>
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import ProcessingProgress from '../components/ProcessingProgress.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { call } from '../api'
import { money } from '../format'
import { newId } from '../offline'
import { t } from '../i18n'
import Icon from './Icon.vue'
import B2BHowTo from './B2BHowTo.vue'
const props = defineProps({ invoice: Object, profile: String, offline: Boolean, canSubmit: Boolean, canPay: Boolean })
const emit = defineEmits(['close','created','busy','pay'])
const saved = ref(null)
const dialog = ref(null), info = ref(null), review = ref(null), quantities = ref({}), serials = ref({}), batches = ref({}), postingDate = ref(''), reason = ref(''), approval = ref(''), loading = ref(true), busy = ref(false), error = ref('')
const previousFocus = document.activeElement
let alive = true, attempt
const selected = computed(() => (info.value?.items || []).filter(row => Number(quantities.value[row.name]) > 0).map(row => ({name:row.name,qty:Number(quantities.value[row.name]),serial_no:serials.value[row.name] || '',batch_no:batches.value[row.name] || ''})))
const invalidQuantity = computed(() => (info.value?.items || []).some(row => !Number.isFinite(Number(quantities.value[row.name])) || Number(quantities.value[row.name]) < 0 || Number(quantities.value[row.name]) > row.remaining))
const payload = () => ({items:selected.value,posting_date:postingDate.value,reason:reason.value,approval_request:approval.value.trim() || null})
async function perform(action) { if(busy.value || props.offline)return;busy.value=true;emit('busy',true);error.value='';try{await action()}catch(err){if(alive)error.value=err.message}finally{busy.value=false;emit('busy',false)} }
async function preview(){await perform(async()=>{const result=await call('esafepos.api.b2b_returns.preview_return',{pos_profile:props.profile,invoice:props.invoice.name,payload:payload()});if(alive)review.value=result})}
async function save(){await perform(async()=>{const value=payload(),signature=JSON.stringify(value);if(!attempt||attempt.signature!==signature)attempt={signature,key:newId()};const result=await call('esafepos.api.b2b_returns.save_return',{pos_profile:props.profile,invoice:props.invoice.name,payload:value,expected_total:Math.abs(review.value.grand_total),idempotency_key:attempt.key},{timeout:60000});if(alive){attempt=null;saved.value=result}})}
async function submit(){if(!props.canSubmit || saved.value?.docstatus!==0)return;await perform(async()=>{const result=await call('esafepos.api.b2b_returns.submit_return',{pos_profile:props.profile,name:saved.value.name,modified:saved.value.modified,expected_total:Math.abs(saved.value.grand_total)},{timeout:60000});if(alive)saved.value=result})}
function close(){if(!busy.value){if(saved.value)emit('created',saved.value);else emit('close')}}
function trapFocus(event){const nodes=[...dialog.value.querySelectorAll('button:not(:disabled),input:not(:disabled),textarea:not(:disabled),summary')];const first=nodes[0],last=nodes.at(-1);if(event.shiftKey&&(document.activeElement===first||document.activeElement===dialog.value)){event.preventDefault();last?.focus()}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus()}}
onMounted(async()=>{try{const value=await call('esafepos.api.b2b_returns.returnable_items',{pos_profile:props.profile,invoice:props.invoice.name});if(alive){info.value=value;postingDate.value=value.today;for(const row of value.items){quantities.value[row.name]=0;batches.value[row.name]=row.batch_no}}}catch(err){if(alive)error.value=err.message}finally{loading.value=false;await nextTick();dialog.value?.focus()}})
onBeforeUnmount(()=>{alive=false;emit('busy',false);previousFocus?.focus()})
</script>

<style scoped>
.b2b-return-dialog{width:min(960px,100%);max-width:960px;display:flex;flex-direction:column;gap:16px}.b2b-return-dialog>*{flex-shrink:0}.b2b-return-dialog .b2b-section-heading{padding:0 0 10px;position:sticky;top:0;background:var(--card-bg);z-index:1}.b2b-return-dialog p{font-size:12px;line-height:1.7;margin:0}.b2b-return-dialog table{width:100%;border-collapse:collapse;min-width:560px;font-size:12px}.b2b-return-dialog td,.b2b-return-dialog th{padding:12px 8px;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}.b2b-return-dialog th{background:var(--surface-2)}.b2b-return-dialog small{display:block;margin-top:5px;color:var(--text-muted)}.b2b-return-dialog label{display:flex;flex-direction:column;gap:6px;font-size:12px}.b2b-return-dialog :is(input,textarea){padding:10px;min-height:44px;border:1px solid var(--border);border-radius:6px;background:var(--input-bg);color:var(--text);min-width:0;width:100%}.b2b-return-dialog td:last-child{width:130px}.b2b-return-dialog td label{margin-top:12px}.b2b-return-total{display:flex;justify-content:space-between;gap:16px;align-items:center}.b2b-return-total strong{font-size:22px}.b2b-return-dialog .btn{min-height:44px}.b2b-return-dialog :is(input,textarea,button):focus-visible{outline:2px solid var(--brand);outline-offset:2px}
</style>
