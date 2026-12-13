<template>
  <Teleport to="body">
    <div class="b2b-share-backdrop" @keydown="keyboard">
      <section ref="dialog" class="b2b-share-modal" role="dialog" aria-modal="true" :aria-labelledby="titleId" tabindex="-1">
        <header class="share-heading"><div><h2 :id="titleId">{{ t(doctype === 'Sales Invoice' ? 'Share e-invoice' : 'Share customer document') }}</h2><p>{{ name }}</p></div><button type="button" class="share-close" :aria-label="t('Close sharing')" @click="emit('close')"><Icon name="close" :size="22" /></button></header>
        <p v-if="loading" class="share-loading" role="status">{{ t('Preparing customer document and balances…') }}</p>
        <div v-else-if="loadError" class="share-load-error" role="alert"><p>{{ loadError }}</p><button class="btn btn-outline" @click="load">{{ t('Retry') }}</button></div>
        <div v-else-if="details" class="share-layout">
          <div class="share-controls">
            <section v-if="details.document.account" class="share-balance"><span>{{ t('Customer outstanding') }}</span><strong>{{ money(details.document.account.outstanding, details.document.account.currency) }}</strong><small>{{ t('Overdue') }}: {{ money(details.document.account.overdue, details.document.account.currency) }}</small><small v-if="details.document.account.credit">{{ t('Customer credit') }}: {{ money(details.document.account.credit, details.document.account.currency) }}</small><small v-if="details.document.account.pending_cheques">{{ t('Cheques awaiting clearance') }}: {{ money(details.document.account.pending_cheques, details.document.account.currency) }}</small><small>{{ t('Updated') }} {{ details.document.account.refreshed_at }}</small></section>
            <p v-if="details.document.invoice_outstanding !== null && details.document.invoice_outstanding !== undefined" class="share-invoice-owed">{{ t(details.document.is_return ? 'Credit available' : 'Invoice outstanding') }} <b>{{ money(details.document.is_return ? Math.abs(details.document.invoice_outstanding) : details.document.invoice_outstanding, details.document.invoice_outstanding_currency || details.document.currency) }}</b></p>
            <label>{{ t('Customer WhatsApp number') }}<input v-model="mobile" type="tel" autocomplete="tel" :placeholder="t('Optional — choose a contact in WhatsApp')" /></label>
            <label>{{ t('Message') }}<textarea v-model="message" rows="7" :disabled="working" /></label>
            <label v-if="details.url">{{ t('E-invoice link') }}<input :value="details.url" readonly dir="ltr" @focus="$event.target.select()" /></label>
            <p v-if="details.url" class="share-help">{{ t(details.document.account ? 'The link includes this document and the customer account balance shown here.' : 'The link includes this customer document.') }} {{ t('Expires') }} {{ expiry }}</p>
            <p v-else class="share-help">{{ t('Submit this document to create a customer link. Authorized draft exports are marked Draft.') }}</p>
            <p v-if="mobileError" class="share-error" role="alert">{{ mobileError }}</p>
            <div class="share-actions">
              <a v-if="details.url && details.whatsapp_enabled" class="btn btn-primary" :href="whatsappHref || undefined" :aria-disabled="!whatsappHref || working" target="_blank" rel="noopener noreferrer" @click="openWhatsApp"><Icon name="whatsapp" /> {{ t('WhatsApp') }}</a>
              <button v-if="details.url" class="btn btn-outline" :disabled="working" @click="copyLink">{{ t('Copy link') }}</button>
              <button v-if="details.url && nativeShare && details.whatsapp_enabled" class="btn btn-outline" :disabled="working" @click="shareLink">{{ t('Share link…') }}</button>
            </div>
            <p v-if="!details.whatsapp_enabled" class="share-help">{{ t('WhatsApp sharing is disabled in Customer messaging settings.') }}</p>
            <section class="share-files"><h3>{{ t('PDF and image') }}</h3><p class="share-help">{{ t('Prepare a file, then share it through the tablet share sheet. Choose WhatsApp there, or download and attach the file.') }}</p>
              <div class="share-actions"><button class="btn btn-outline" :disabled="working || session.offline" @click="preparePdf"><Icon name="report" /> {{ t(preparing === 'pdf' ? 'Preparing PDF…' : 'Get PDF') }}</button><button class="btn btn-outline" :disabled="working || session.offline" @click="prepareImage"><Icon name="image" /> {{ t(preparing === 'image' ? 'Preparing image…' : 'Get image') }}</button></div>
              <div v-if="pdfFile" class="share-file-row"><span><Icon name="report" /> {{ pdfFile.name }}</span><div class="share-actions"><a class="btn btn-outline" :href="pdfUrl" :download="pdfFile.name">{{ t('Download PDF') }}</a><button v-if="canSharePdf && details.whatsapp_enabled" class="btn btn-primary" :disabled="working" @click="shareFile(pdfFile)">{{ t('Share PDF…') }}</button></div></div>
              <div v-if="imageFile" class="share-file-row"><span><Icon name="image" /> {{ imageFile.name }}</span><div class="share-actions"><a class="btn btn-outline" :href="imageUrl" :download="imageFile.name">{{ t('Download image') }}</a><button v-if="canShareImage && details.whatsapp_enabled && details.image_sharing_enabled" class="btn btn-primary" :disabled="working" @click="shareFile(imageFile)">{{ t('Share image…') }}</button></div><img :src="imageUrl" :alt="t('Customer invoice image preview')" /></div>
              <p v-if="(pdfFile && !canSharePdf) || (imageFile && !canShareImage)" class="share-help">{{ t('This browser does not support sharing this file directly. Download it and attach it in WhatsApp.') }}</p>
            </section>
            <p v-if="status" class="share-status" role="status">{{ status }}</p><p v-if="error" class="share-error" role="alert">{{ error }}</p>
            <button class="btn btn-outline share-refresh" :disabled="working || session.offline" @click="refreshDetails"><Icon name="refresh" /> {{ t('Refresh document and balance') }}</button>
          </div>
          <section class="share-preview"><h3>{{ t('Customer document preview') }}</h3><iframe :srcdoc="details.html" sandbox="allow-same-origin" tabindex="-1" :title="t('Customer document preview')" /><p class="share-help">{{ t('The PDF, image and customer link include the document details, discounts, payment status and account balance shown here.') }}</p></section>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { call } from '../api'
import { money } from '../format'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
import { b2bWhatsAppUrl, canShareB2BFile, shareB2BFile, b2bPdfFile, downloadB2BFile, b2bDocumentImage, copyB2BText } from '../b2bSharing'

const props = defineProps({ doctype: { type: String, required: true }, name: { type: String, required: true }, profile: String, initialAction: String })
const emit = defineEmits(['close'])
const session = useSessionStore(), dialog = ref(null), titleId = `b2b-share-${crypto.randomUUID()}`
const details = ref(null), mobile = ref(''), message = ref(''), loading = ref(false), loadError = ref(''), error = ref(''), status = ref(''), preparing = ref(''), sharing = ref(false)
const pdfFile = ref(null), pdfUrl = ref(''), imageFile = ref(null), imageUrl = ref('')
const working = computed(() => Boolean(preparing.value || sharing.value || loading.value))
const nativeShare = Boolean(navigator.share)
const canSharePdf = computed(() => canShareB2BFile(pdfFile.value)), canShareImage = computed(() => canShareB2BFile(imageFile.value))
const expiry = computed(() => details.value?.expires ? new Date(details.value.expires * 1000).toLocaleDateString() : '')
const whatsappHref = computed(() => { try { return b2bWhatsAppUrl(mobile.value, message.value, details.value?.country_code) } catch { return '' } })
const mobileError = computed(() => mobile.value.trim() && !whatsappHref.value ? t('Enter a valid mobile number including its country code.') : '')
const previousFocus = document.activeElement
let generation = 0, defaultMessage = ''
const args = () => ({ pos_profile: props.profile || session.posProfile, doctype: props.doctype, name: props.name })

function clearFiles() {
  if (pdfUrl.value) URL.revokeObjectURL(pdfUrl.value)
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
  pdfFile.value = null; imageFile.value = null; pdfUrl.value = ''; imageUrl.value = ''
}
function acceptDetails(value, reset = false) {
  const edited = message.value && message.value !== defaultMessage
  details.value = value
  if (reset || !edited) message.value = value.message || ''
  if (reset) mobile.value = value.mobile || ''
  defaultMessage = value.message || ''
}
async function load() {
  const current = ++generation
  clearFiles(); details.value = null; loading.value = true; loadError.value = ''; error.value = ''; status.value = ''; preparing.value = ''
  try {
    if (props.profile && props.profile !== session.posProfile) throw new Error(t('Return to the document outlet before sharing.'))
    const value = await call('esafepos.api.b2b_sharing.prepare', args())
    if (current === generation) acceptDetails(value, true)
  } catch (err) { if (current === generation) loadError.value = err.message }
  finally { if (current === generation) loading.value = false }
  await nextTick(); dialog.value?.focus()
  if (current === generation && details.value && !loadError.value) {
    if (props.initialAction === 'pdf') await preparePdf()
    else if (props.initialAction === 'image') await prepareImage()
  }
}
watch(() => [props.doctype, props.name, props.profile, session.posProfile], load, { immediate: true })
async function refreshDetails() {
  if (working.value) return
  const current = generation
  preparing.value = 'refresh'; error.value = ''; status.value = ''
  try {
    const value = await call('esafepos.api.b2b_sharing.prepare', args())
    if (current === generation) { clearFiles(); acceptDetails(value) }
  } catch (err) { if (current === generation) error.value = err.message }
  finally { if (current === generation) preparing.value = '' }
}
async function preparePdf() {
  const current = generation
  preparing.value = 'pdf'; error.value = ''; status.value = ''
  try {
    const result = await call('esafepos.api.b2b_sharing.export_pdf', args(), { timeout: 60000 })
    if (current !== generation) return
    clearFiles(); acceptDetails(result.details)
    pdfFile.value = b2bPdfFile(result); pdfUrl.value = URL.createObjectURL(pdfFile.value)
    downloadB2BFile(pdfUrl.value, pdfFile.value.name)
    status.value = t('PDF ready. Download it or choose Share PDF to send through WhatsApp on your device.')
  } catch (err) { if (current === generation) error.value = err.message }
  finally { if (current === generation) preparing.value = '' }
}
async function prepareImage() {
  const current = generation
  preparing.value = 'image'; error.value = ''; status.value = ''
  try {
    const value = await call('esafepos.api.b2b_sharing.prepare', args())
    if (current !== generation) return
    const image = await b2bDocumentImage(value.html, props.name)
    if (current !== generation) return
    clearFiles(); acceptDetails(value); imageFile.value = image; imageUrl.value = URL.createObjectURL(image)
    downloadB2BFile(imageUrl.value, image.name)
    status.value = t('Image ready. Download it or choose Share image to send through WhatsApp on your device.')
  } catch (err) { if (current === generation) error.value = err.message }
  finally { if (current === generation) preparing.value = '' }
}
function openWhatsApp(event) {
  if (!whatsappHref.value || working.value) { event.preventDefault(); return }
  status.value = t('WhatsApp opens with the prepared message. Review and send it there.')
}
async function copyLink() { try { await copyB2BText(details.value.url); status.value = t('E-invoice link copied') } catch (err) { error.value = err.message } }
async function shareLink() {
  sharing.value = true; error.value = ''
  try { await navigator.share({ title: props.name, text: message.value.replace(details.value.url, '').trim(), url: details.value.url }); status.value = t('Device share sheet opened. Choose WhatsApp to continue.') }
  catch (err) { if (err.name !== 'AbortError') error.value = t('Device sharing is unavailable. Use WhatsApp or Copy link instead.') }
  finally { sharing.value = false }
}
async function shareFile(file) {
  sharing.value = true; error.value = ''
  try { await shareB2BFile(file, props.name, message.value); status.value = t('Device share sheet opened. Choose WhatsApp to continue.') }
  catch (err) { if (err.name !== 'AbortError') error.value = err.message }
  finally { sharing.value = false }
}
function keyboard(event) {
  if (event.key === 'Escape') { event.preventDefault(); emit('close'); return }
  if (event.key !== 'Tab') return
  const nodes = [...dialog.value.querySelectorAll('button:not(:disabled), a[href], input:not(:disabled), textarea:not(:disabled), [tabindex="0"]')]
  if (!nodes.length) { event.preventDefault(); return }
  const first = nodes[0], last = nodes.at(-1)
  if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog.value)) { event.preventDefault(); last.focus() }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
}
onBeforeUnmount(() => { generation++; clearFiles(); previousFocus?.focus() })
</script>

<style scoped>
.b2b-share-backdrop{position:fixed;inset:0;z-index:240;display:flex;align-items:center;justify-content:center;background:rgba(9,20,38,.55);padding:24px;overscroll-behavior:contain}.b2b-share-modal{width:min(1160px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden;background:var(--card-bg);border:1px solid var(--border);border-radius:12px;color:var(--text);box-shadow:var(--shadow-md);outline:none}.share-heading{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:18px 22px;border-bottom:1px solid var(--border);flex-shrink:0}.share-heading h2{font-size:20px;margin:0}.share-heading p{font-size:12px;color:var(--text-muted);margin:5px 0 0}.share-close{display:flex;align-items:center;justify-content:center;width:44px;height:44px;border-radius:8px;color:var(--text)}.share-close:hover{background:var(--surface-2)}.share-layout{display:grid;grid-template-columns:minmax(300px,.9fr) minmax(0,1.2fr);min-height:0;overflow:auto}.share-controls{padding:22px;min-width:0}.share-preview{padding:22px;border-inline-start:1px solid var(--border);background:var(--page-bg);min-width:0}.share-preview h3,.share-files h3{font-size:14px;margin:0 0 12px}.share-preview iframe{width:100%;height:650px;border:1px solid var(--border);background:white;border-radius:6px}.share-balance{display:grid;gap:5px;padding:16px 18px;border-inline-start:3px solid var(--brand);background:var(--surface-2);border-radius:6px;margin-bottom:12px}.share-balance>span{font-size:12px;color:var(--text-muted)}.share-balance strong{font-size:25px;color:var(--brand-dark);letter-spacing:-.5px}.share-balance small{font-size:11px;color:var(--text-muted);line-height:1.6}.share-invoice-owed{display:flex;justify-content:space-between;gap:12px;font-size:12px}.share-controls label{display:grid;gap:6px;font-size:12px;font-weight:600;margin-top:15px}.share-controls input,.share-controls textarea{width:100%;min-width:0;padding:10px 12px;min-height:44px;background:var(--input-bg);border:1px solid var(--border);border-radius:7px;color:var(--text);font:inherit;line-height:1.5}.share-controls textarea{resize:vertical}.share-controls input[readonly]{font-size:11px}.share-actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:12px}.b2b-share-modal .btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:44px;font-size:12px;text-decoration:none}.b2b-share-modal .btn[aria-disabled=true]{pointer-events:none;opacity:.5}.share-help{font-size:11px;line-height:1.6;color:var(--text-muted);margin:9px 0}.share-files{border-top:1px solid var(--border);padding-top:18px;margin-top:20px}.share-file-row{padding:14px 0;border-bottom:1px solid var(--border)}.share-file-row>span{display:flex;align-items:center;gap:6px;font-size:12px;overflow-wrap:anywhere}.share-file-row>img{width:100%;max-height:220px;object-fit:contain;object-position:top;margin-top:12px;background:white}.share-error,.share-load-error{color:var(--red);font-size:12px;line-height:1.6}.share-status{font-size:12px;line-height:1.6;background:var(--surface-2);padding:12px;border-radius:7px}.share-refresh{margin-top:14px}.share-loading,.share-load-error{padding:28px}.share-controls :is(input,textarea,button,a):focus-visible,.share-close:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
@media(max-width:900px){.share-layout{grid-template-columns:1fr}.share-preview{border-inline-start:0;border-top:1px solid var(--border)}.share-preview iframe{height:580px}}@media(max-width:560px){.b2b-share-backdrop{padding:0}.b2b-share-modal{height:100dvh;max-height:100dvh;border-radius:0;border:0}.share-heading{padding:12px 16px}.share-heading h2{font-size:18px}.share-controls,.share-preview{padding:17px}.share-controls input,.share-controls textarea{font-size:16px}.share-actions>.btn{flex:1;min-width:125px}.share-controls textarea{min-height:200px}.share-preview iframe{height:520px}}
</style>
