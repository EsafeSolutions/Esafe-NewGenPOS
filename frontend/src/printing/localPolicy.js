// Local printing uses the same cached cashier authority as offline selling.
// Native origin approval, exact printer grants and durable intent keys still apply.
export function receiptIdentity(receipt, invoiceMode = 'POS Invoice') {
  return `${receipt.doctype || invoiceMode}:${receipt.idempotency_key || receipt.name}`
}
export function receiptAuthority(receipt, session, newSale = false) {
  if (!receipt?.name || !session.user || session.locked || session.reportsOnly) throw new Error('Unlock your saved cashier session before printing.')
  const profile = receipt.pos_profile || session.posProfile
  if (profile !== session.posProfile) throw new Error('Use the saved outlet for local receipt printing.')
  if (!['POS Invoice', 'Sales Invoice'].includes(receipt.doctype || session.invoiceMode || 'POS Invoice')) throw new Error('Use a saved POS or sales-invoice receipt.')
  const cash = (receipt.payments || []).some(payment => Number(payment.amount) > 0 &&
    (session.paymentModes || []).some(mode => mode.mode_of_payment === payment.mode_of_payment && mode.type === 'Cash'))
  return { key: receiptIdentity(receipt, session.invoiceMode), user: session.user, profile,
    reference: { doctype: receipt.doctype || session.invoiceMode || 'POS Invoice', name: receipt.name },
    saleKey: receipt.idempotency_key || '', newSale,
    cashEligible: Boolean(newSale && !receipt.is_return && !receipt.on_account?.amount &&
      !(Number(receipt.outstanding_amount) > 0.005) && Number(receipt.grand_total) > 0 && cash &&
      session.permissions?.sell !== false && !session.sellBlockedBy && !session.shiftComputerBlocked &&
      session.registerSession?.workstation_allowed !== false && session.registerSession?.name && session.registerSession.status !== 'Closed') }
}
export function assertLocalPrint(record, session, binding, authority) {
  if (!session.user || record.user !== session.user || record.profile !== session.posProfile || session.locked || session.reportsOnly) {
    throw new Error('This local print belongs to another cashier or outlet. Unlock the original saved session.')
  }
  if (record.role === 'receipt') {
    if (!authority || authority.user !== record.user || authority.profile !== record.profile ||
        authority.reference.name !== record.reference.name || authority.reference.doctype !== record.reference.doctype) throw new Error('The local receipt snapshot is missing.')
    if ((record.reprintOf || record.reference?.reprint) && session.permissions?.can_reprint === false) throw new Error('You are not allowed to reprint a receipt.')
    return
  }
  if (record.role !== 'drawer') throw new Error('This document needs server authorization.')
  const saved = binding.drawer || {}, drawer = record.drawer || {}
  if (!saved.enabled || saved.printerId !== binding.receipt || record.printerId !== binding.receipt ||
      ['pin', 'onMs', 'offMs'].some(key => drawer[key] !== saved[key])) throw new Error('Use the saved drawer policy and exact approved receipt printer.')
  if (drawer.mode === 'payment') {
    if (!saved.automatic || !authority?.cashEligible || authority.user !== record.user || authority.profile !== record.profile ||
        authority.reference.name !== record.reference.name || authority.reference.doctype !== record.reference.doctype) throw new Error('This is not a locally saved eligible cash sale.')
  } else if (drawer.mode === 'manual') {
    const shared = session.settings?.shift_scope === 'Per outlet' && session.settings?.shared_shift_management
    const owner = session.registerSession?.opened_by
    if (!session.permissions?.can_cash_out || !session.registerSession?.name || session.registerSession.status === 'Closed' ||
        session.registerSession.workstation_allowed === false || (owner && owner !== session.user && !session.permissions?.is_manager && !shared) ||
        record.reference.doctype !== 'POS Register Session' || record.reference.name !== session.registerSession.name) throw new Error('Use your open saved register and cash-out permission.')
  } else throw new Error('Drawer setup tests require server authorization.')
}
