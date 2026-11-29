import { receiptImage, whatsappUrl } from './customerMessaging'

export function b2bWhatsAppUrl(mobile, message, countryCode = '94') {
  return String(mobile || '').trim() ? whatsappUrl(mobile, message, countryCode) : `https://wa.me/?text=${encodeURIComponent(message)}`
}

export function canShareB2BFile(file) {
  try { return Boolean(file && navigator.share && navigator.canShare?.({ files: [file] })) }
  catch { return false }
}

// Called directly from a click after preparation: no network or rendering await
// can consume the tablet's transient user activation before navigator.share.
export function shareB2BFile(file, title, message) {
  if (!canShareB2BFile(file)) throw new Error('File sharing is unavailable here. Download the file and attach it in WhatsApp.')
  return navigator.share({ files: [file], title, text: message })
}

export function b2bPdfFile(result) {
  const bytes = Uint8Array.from(atob(result.data), character => character.charCodeAt(0))
  return new File([bytes], result.filename, { type: 'application/pdf' })
}

export function downloadB2BFile(url, filename) {
  const anchor = document.createElement('a')
  anchor.href = url; anchor.download = filename; anchor.rel = 'noopener'
  document.body.appendChild(anchor); anchor.click(); anchor.remove()
}

export async function b2bDocumentImage(html, name) {
  const frame = document.createElement('iframe')
  frame.setAttribute('sandbox', 'allow-same-origin')
  frame.setAttribute('aria-hidden', 'true')
  frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:794px;height:1123px;border:0;pointer-events:none;'
  let timeout
  try {
    await new Promise((resolve, reject) => {
      timeout = setTimeout(() => reject(new Error('The document preview took too long. Retry or download its PDF.')), 15000)
      frame.onload = resolve
      frame.srcdoc = html
      document.body.appendChild(frame)
    })
    clearTimeout(timeout)
    const node = frame.contentDocument.querySelector('.b2b-share-document')
    if (!node) throw new Error('The customer document preview is unavailable. Refresh and retry.')
    if (node.scrollHeight * 794 * 4 > 24000000) throw new Error('This document is too long for one image. Download its PDF or share the e-invoice link.')
    return await receiptImage(node, name)
  } finally { clearTimeout(timeout); frame.remove() }
}

export async function copyB2BText(text) {
  try { await navigator.clipboard.writeText(text); return }
  catch { /* Older tablet browsers can still copy during this click. */ }
  const field = document.createElement('textarea'), previous = document.activeElement
  field.value = text; field.setAttribute('readonly', ''); field.style.cssText = 'position:fixed;left:-10000px;top:0'
  document.body.appendChild(field); field.select()
  let copied
  try { copied = document.execCommand('copy') } finally { field.remove(); previous?.focus() }
  if (!copied) throw new Error('Copy was blocked. Select the message or link and copy it manually.')
}
