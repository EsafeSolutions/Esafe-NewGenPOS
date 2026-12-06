import { reactive } from 'vue'

// Each request owns its entry. Concurrent requests and failures cannot clear
// another operation's progress; labels never contain invoice/customer data.
export const processingOperations = reactive([])
let sequence = 0
export function beginOperation(label, detail = '') {
  const id = ++sequence
  processingOperations.push({ id, label, detail, startedAt: Date.now() })
  return () => {
    const index = processingOperations.findIndex(operation => operation.id === id)
    if (index !== -1) processingOperations.splice(index, 1)
  }
}
export async function withOperation(label, work, detail = '') {
  const finish = beginOperation(label, detail)
  try { return await work() }
  finally { finish() }
}
export function requestProgressLabel(method) {
  // Routine monitoring must not make an idle till look busy.
  if (/closing_entry_status|app_revision|catalog_sync\.revision|record_event|heartbeat|poll_|get_alarms|pending_reminders/.test(method)) return null
  if (/submit_sale|create_customer_invoice|complete_exchange|create_return|submit_exchange/.test(method)) return 'Completing sale…'
  if (/close_register|retry_closing|retry_days|close_shared|close_all/.test(method)) return 'Processing shift closing…'
  if (/open_register/.test(method)) return 'Opening register…'
  if (/print|receipt_output|document_pdf/.test(method)) return 'Preparing print job…'
  if (/closing_report/.test(method)) return 'Scanning shift issues…'
  if (/upload|sync_offline/.test(method)) return 'Uploading saved work…'
  if (/create_|save_|set_|update_|submit_|enable_|delete_|cancel_|approve_|pay_/.test(method)) return 'Saving changes…'
  return 'Loading…'
}
