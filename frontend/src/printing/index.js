import { fromBase64 } from '@esafe/printer-manager'
import { call } from '../api'
import { useSessionStore } from '../stores/session'
import { createEsafeService } from './esafe.js'
import { selfContainedHtml } from './documents.js'
import { createDrawerController } from './drawer.js'
import { receiptLayoutFor, receiptHtmlOptions } from '../receiptLayout.js'
import { receiptPdf } from './receiptPdf.js'
import { saveDevicePreference, deviceToken } from '../deviceSettings'
import { withOperation } from '../processing.js'
import { printJournal } from './journal.js'
import { receiptAuthority, assertLocalPrint } from './localPolicy.js'
import { localPrintImage } from './assets.js'

export async function rememberLocalReceipt(receipt, { newSale = false } = {}) {
  const authority = receiptAuthority(receipt, useSessionStore(), newSale)
  authority.localKey = `${authority.key}:${receipt.name}`
  const key = 'receipt-authority:' + authority.localKey
  if (!navigator.locks) throw new Error('Local printing requires Web Locks. Use current Chrome or Edge.')
  return navigator.locks.request(key, async () => {
    const previous = (await printJournal.setting(key))?.receiptAuthority
    if (previous?.user === authority.user && previous?.newSale) {
      authority.newSale = true; authority.cashEligible = previous.cashEligible
    }
    await printJournal.saveSetting(key, { receiptAuthority: authority })
    return authority
  })
}

export const printManager = createEsafeService({
  canReport: record => {
    const session = useSessionStore()
    return record.user === session.user && !session.offline
  },
  onBindingSaved: (profile, value) => saveDevicePreference(profile, 'printers', value),
  authorize: async (record) => {
    if (record.localAuthorization) {
      const binding = await printManager.binding(record.profile)
      const authority = record.localKey ? (await printJournal.setting('receipt-authority:' + record.localKey))?.receiptAuthority : null
      return assertLocalPrint(record, useSessionStore(), binding, authority)
    }
    return call('esafepos.api.esafe_printing.register_intent', {
    pos_profile: record.profile, request_id: record.intentId, workstation: record.workstation,
    payload_hash: record.payloadHash, reference: record.reference, role: record.role, output: record.format,
    reprint_of: record.reprintOf || '', automatic: record.automatic ? 1 : 0,
    printer_id: record.printerId, drawer: record.drawer || null,
    device_token: deviceToken(),
    })
  },
  report: async (record) => {
    if (record.localAuthorization) {
      const result = await call('esafepos.api.esafe_printing.sync_local_event', {
        pos_profile: record.profile, request_id: record.intentId, workstation: record.workstation,
        payload_hash: record.payloadHash, reference: record.reference, role: record.role, output: record.format,
        printer_id: record.printerId, reprint_of: record.reprintOf || '', drawer: record.drawer || null,
        sale_key: record.saleKey || '', state: record.state, job_id: record.agentJobId || '',
        certainty: record.certainty || '', detail: record.error || '', device_token: deviceToken(),
      }, { progress: false })
      if (result?.awaiting_sale) throw new Error('The sale is still queued; print evidence is retained locally.')
      return result
    }
    return call('esafepos.api.esafe_printing.record_event', {
    request_id: record.intentId, state: record.state, job_id: record.agentJobId || '',
    certainty: record.certainty || '', detail: record.error || '',
    })
  },
})
export const cashDrawer = createDrawerController(printManager, (profile, doctype, name) =>
  call('esafepos.api.cash_drawer.payment_eligibility', { pos_profile: profile, doctype, name }),
  { localAuthority: receipt => rememberLocalReceipt(receipt, { newSale: true }) })
export function silentPrinting(session = useSessionStore()) { return !!session.settings?.esafe_printing?.silent && !session.offline }
export function nativeReceipt(receipt, source, options = {}) {
  return withOperation('Preparing receipt…', () => prepareReceipt(receipt, source, options))
}
async function prepareReceipt(receipt, source, { reprint = false, automatic = false, shouldPrint = () => true, beforeDispatch } = {}) {
  const session = useSessionStore(), config = receipt.printing_defaults || session.settings.esafe_printing || {}, profile = receipt.pos_profile || session.posProfile
  if (!config.silent) return null
  if (!source) throw new Error('The receipt snapshot is not ready.')
  // Keep an attached, immutable render source even if the cashier starts the
  // next sale while IndexedDB or the native connection is being prepared.
  const snapshot = source.cloneNode(true), originals = [...source.querySelectorAll('img')], images = [...snapshot.querySelectorAll('img')]
  for (const image of images) { image.removeAttribute('src'); image.removeAttribute('srcset') }
  snapshot.id = 'local-receipt-snapshot-' + crypto.randomUUID()
  snapshot.setAttribute('aria-hidden', 'true')
  snapshot.style.cssText += `;position:fixed;left:-10000px;top:0;width:${source.getBoundingClientRect().width || 300}px;pointer-events:none`
  let authority, dimensions
  try {
    authority = await rememberLocalReceipt(receipt)
    for (const [index, image] of images.entries()) {
      const data = await localPrintImage(originals[index])
      if (data) image.src = data
      else image.remove()
    }
    source.ownerDocument.body.appendChild(snapshot)
    const binding = await printManager.binding(profile)
    dimensions = await receiptPdf(snapshot, { ...receiptLayoutFor(snapshot, binding), local: true, company: receipt.company })
  } finally { snapshot.remove() }
  const key = reprint ? crypto.randomUUID() : `receipt:${authority.key}:original`
  const format = 'pdf', data = dimensions.data
  if (!shouldPrint()) return null
  if (beforeDispatch) await beforeDispatch()
  if (!shouldPrint()) return null
  const previous = printManager.state.jobs.find((j) => j.reference?.name === receipt.name && j.role === 'receipt')
  return printManager.dispatch({ key, profile, role: 'receipt', format, data,
    options: dimensions ? { ...receiptHtmlOptions(dimensions, config.copies || 1), duplex: 'none', color: false } : { copies: config.copies || 1 },
    title: `Receipt ${receipt.name}`, reference: { doctype: receipt.doctype || session.invoiceMode || 'POS Invoice', name: receipt.name, reprint: reprint ? 1 : 0 },
    reprintOf: reprint ? previous?.intentId || '' : '', user: session.user, automatic,
    localAuthorization: true, localKey: authority.localKey, saleKey: authority.saleKey })
}
export function nativeDocument(doctype, name, options = {}) {
  return withOperation('Preparing document for printing…', () => prepareDocument(doctype, name, options))
}
async function prepareDocument(doctype, name, { profile, key } = {}) {
  const session = useSessionStore()
  if (!silentPrinting(session)) return null
  profile = profile || session.posProfile
  key = key || `document:${doctype}:${name}:original`
  // Keep a manual browser route even if PDF preparation fails before dispatch.
  await printManager.rememberDocument({ key, doctype, name, profile, user: session.user })
  const rendered = await call('esafepos.api.esafe_printing.document_pdf', { doctype, name }, {timeout:60000})
  const paper = session.settings.esafe_printing?.document_paper === 'Letter' ? { width: 215.9, height: 279.4 } : { width: 210, height: 297 }
  return printManager.dispatch({ key, profile,
    role: 'document', format: 'pdf', data: fromBase64(rendered.data), title: `${doctype} ${name}`,
    options: { copies: session.settings.esafe_printing?.copies || 1, size: paper, scale: 'actual' },
    reference: { doctype, name }, user: session.user })
}
export function nativeElement(source, reference, options = {}) {
  return withOperation('Preparing print job…', () => prepareElement(source, reference, options))
}
async function prepareElement(source, reference, { role = 'report', title, key, width = 80, receipt = true } = {}) {
  const session = useSessionStore()
  if (!silentPrinting(session)) return null
  const doc = await selfContainedHtml(source, { receipt, width })
  return printManager.dispatch({ key: key || crypto.randomUUID(), profile: session.posProfile, role, format: 'html', data: doc.html,
    title: title || reference.name, reference, user: session.user, options: { copies: session.settings.esafe_printing?.copies || 1, size: { width: doc.width, height: doc.height }, margins: 0, scale: 'actual' } })
}
export function printStatusMessage(record) {
  if (!record) return 'The document is ready for browser printing.'
  return record.state === 'unknown' ? 'Print acceptance is uncertain. Check Printing → Print jobs before retrying or using browser print.'
    : record.state === 'cancelled' ? 'The print job was cancelled. Check the printer before requesting another copy.'
    : record.state === 'completed' ? 'Windows reported completion. Check the printer for paper output.'
    : record.state === 'prepared' ? 'The print intent is prepared. Open Printing → Print jobs to retry its submission.'
    : record.state === 'failed' ? `Printing failed: ${record.error || 'See Recent jobs.'}`
      : 'Print job accepted by Esafe. Check the printer for paper output.'
}
