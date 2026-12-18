import assert from 'node:assert/strict'
import { receiptIdentity, receiptAuthority, assertLocalPrint } from './src/printing/localPolicy.js'
const session={user:'cashier',posProfile:'Till',invoiceMode:'POS Invoice',permissions:{sell:true,can_cash_out:true,can_reprint:true},registerSession:{name:'SHIFT',status:'Open'},paymentModes:[{mode_of_payment:'Cash',type:'Cash'}]}
const receipt={name:'QUEUED-sale-1',idempotency_key:'sale-1',offline:true,grand_total:100,payments:[{mode_of_payment:'Cash',amount:100}]}
const authority=receiptAuthority(receipt,session,true)
assert.equal(authority.cashEligible,true)
assert.equal(receiptIdentity({...receipt,name:'POSTED-INVOICE'}),authority.key,'Posting the queued sale does not change its local original-print identity')
const binding={receipt:'printer',drawer:{enabled:true,automatic:true,printerId:'printer',pin:0,onMs:100,offMs:500}}
const record={user:'cashier',profile:'Till',role:'receipt',reference:authority.reference}
assert.doesNotThrow(()=>assertLocalPrint(record,{...session,offline:true},binding,authority))
for(const altered of [{user:'other'},{posProfile:'other'},{locked:true},{reportsOnly:true}])assert.throws(()=>assertLocalPrint(record,{...session,...altered},binding,authority))
assert.throws(()=>assertLocalPrint({...record,reference:{...record.reference,name:'Other'}},session,binding,authority))
assert.throws(()=>assertLocalPrint({...record,reprintOf:'original'},{...session,permissions:{can_reprint:false}},binding,authority))
for(const altered of [{is_return:true},{on_account:{amount:10}},{outstanding_amount:5},{payments:[{mode_of_payment:'Card',amount:100}]}])assert.equal(receiptAuthority({...receipt,...altered},session,true).cashEligible,false)
const pulse={...record,role:'drawer',printerId:'printer',drawer:{mode:'payment',pin:0,onMs:100,offMs:500}}
assert.doesNotThrow(()=>assertLocalPrint(pulse,session,binding,authority))
assert.throws(()=>assertLocalPrint(pulse,session,{...binding,drawer:{...binding.drawer,automatic:false}},authority))
assert.throws(()=>assertLocalPrint({...pulse,drawer:{...pulse.drawer,pin:1}},session,binding,authority))
const manual={...pulse,reference:{doctype:'POS Register Session',name:'SHIFT'},drawer:{...pulse.drawer,mode:'manual'}}
assert.doesNotThrow(()=>assertLocalPrint(manual,session,binding,null))
assert.throws(()=>assertLocalPrint(manual,{...session,permissions:{can_cash_out:false}},binding,null))
assert.throws(()=>assertLocalPrint(manual,{...session,registerSession:{...session.registerSession,opened_by:'other'}},binding,null))
assert.throws(()=>assertLocalPrint(manual,{...session,registerSession:{...session.registerSession,workstation_allowed:false}},binding,null))
assert.equal(receiptAuthority(receipt,{...session,shiftComputerBlocked:true},true).cashEligible,false)
console.log('PASS cached cashier/outlet policy, stable queued/posted identity, cash-only automatic pulse, saved pin/timings, manual and reprint permissions')
