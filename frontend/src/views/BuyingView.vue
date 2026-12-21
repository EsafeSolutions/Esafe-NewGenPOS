<!-- Copyright (c) 2026 Esafe (PVT) LTD. SPDX-License-Identifier: AGPL-3.0-only -->
<template>
  <section class="buying-workspace">
    <header class="buying-heading">
      <div><h1>{{ t('Buying') }}</h1><p class="muted">{{ t('Receive stock, track supplier balances and make payments.') }}</p></div>
      <div class="buying-heading-actions"><span class="muted">{{ options.company || session.company }}<br />{{ options.currency }}</span><button v-if="allowed && options.can_create_invoice" type="button" class="btn btn-primary" :disabled="locked || buyingDocuments?.locked || session.offline" @click="toggleScanner">{{ t('Scan supplier invoice') }}</button></div>
    </header>
    <p v-if="!allowed" class="card buying-message" role="alert">{{ t('Buying is disabled or your account does not have buying access.') }}</p>
    <template v-else>
      <p v-if="session.offline" class="buying-message buying-error" role="alert">{{ t('Connect to the server to use Buying. Purchases and supplier payments cannot be queued offline.') }}</p>
      <div v-if="error" class="buying-message buying-error" role="alert">{{ error }} <button type="button" class="btn btn-outline" :disabled="busy" @click="refresh">{{ t('Refresh balances') }}</button></div>
      <div v-if="uncertain" class="buying-message buying-error" role="status">{{ t('The posting response was lost. Check this request before entering another purchase or payment.') }} <button type="button" class="btn btn-primary" :disabled="busy || session.offline" @click="retryPosting">{{ t('Check posting result') }}</button></div>
      <p v-if="success" class="buying-message buying-success" role="status">{{ success }}</p>
      <ProcessingProgress v-if="loading" class="buying-message" :label="t('')" />
      <PurchaseInvoiceScanner v-if="ready && scanOpen" :pos-profile="session.posProfile" :currency="options.currency" :supplier="supplier" :cost-accounts="options.cost_accounts" :tax-accounts="options.tax_accounts || []" :can-create-supplier="options.can_create_supplier" :disabled="locked || session.offline" @close="scanOpen = false" @apply="applyScan" @need-supplier="prepareSupplier" />
      <nav v-if="ready && !scanOpen" class="buying-workspace-tabs" :aria-label="t('Buying workspaces')">
        <button class="btn" :class="workspace === 'suppliers' ? 'btn-primary' : 'btn-outline'" :disabled="locked" @click="changeWorkspace('suppliers')">{{ t('Supplier accounts') }}</button>
        <button class="btn" :class="workspace === 'invoices' ? 'btn-primary' : 'btn-outline'" :disabled="locked" @click="changeWorkspace('invoices')">{{ t('All purchase invoices') }}</button>
        <button v-if="options.can_read_orders" class="btn" :class="workspace === 'orders' ? 'btn-primary' : 'btn-outline'" :disabled="locked" @click="changeWorkspace('orders')">{{ t('Purchase orders') }}</button>
        <button class="btn" :class="workspace === 'documents' ? 'btn-primary' : 'btn-outline'" :disabled="locked" @click="changeWorkspace('documents')">{{ t('Buying workflow') }}</button>
      </nav>
      <BuyingDocuments v-if="ready && !scanOpen && workspace !== 'suppliers'" ref="buyingDocuments" :initial-type="workspace === 'orders' ? 'Purchase Order' : 'Purchase Invoice'" @supplier-account="openDocumentSupplier" />
      <div v-else-if="ready && !scanOpen" class="buying-layout">
        <aside class="card supplier-directory" :class="{ 'has-selection': supplier && !showSuppliers }">
          <div class="section-heading"><h2>{{ t('Suppliers') }}</h2><button v-if="options.can_create_supplier" class="btn btn-outline" type="button" :disabled="locked" @click="showNewSupplier = !showNewSupplier">{{ t('Add supplier') }}</button></div>
          <form v-if="showNewSupplier" class="supplier-create" @submit.prevent="createSupplier">
            <fieldset :disabled="locked || session.offline">
              <label>{{ t('Supplier name') }}<input v-model="newSupplier.name" required maxlength="140" autocomplete="organization" /></label>
              <label>{{ t('Supplier group') }}<select v-model="newSupplier.group" required><option value="">{{ t('Select group') }}</option><option v-for="group in options.supplier_groups" :key="group">{{ group }}</option></select></label>
              <button class="btn btn-primary" type="submit">{{ t('Save supplier') }}</button>
            </fieldset>
          </form>
          <label class="supplier-search">{{ t('Find supplier') }}<input v-model="supplierQuery" :disabled="locked" :placeholder="t('Name or code')" @input="searchSuppliers" /></label>
          <ProcessingProgress v-if="supplierLoading" class="muted" :label="t('Searching…')" />
          <div class="supplier-list" :aria-label="t('Suppliers')">
            <button v-for="row in suppliers" :key="row.name" type="button" :disabled="locked" class="supplier-row" :class="{ selected: supplier?.name === row.name }" :aria-pressed="supplier?.name === row.name" @click="selectSupplier(row)">
              <strong>{{ row.supplier_name }}</strong><small v-if="row.name !== row.supplier_name">{{ row.name }}</small><small>{{ row.supplier_group }}</small>
            </button>
            <p v-if="!supplierLoading && !suppliers.length" class="buying-empty">{{ t('No suppliers found. Add a supplier to record a purchase.') }}</p>
          </div>
          <button v-if="suppliers.length && suppliers.length % 30 === 0" class="btn btn-outline load-suppliers" :disabled="busy || supplierLoading" type="button" @click="loadMoreSuppliers">{{ t('More suppliers') }}</button>
        </aside>

        <main v-if="supplier" class="supplier-workspace">
          <header class="supplier-header">
            <div><h2>{{ supplier.supplier_name }}</h2><span class="muted">{{ supplier.name }}</span></div>
            <button type="button" class="btn btn-outline change-supplier" :disabled="locked" @click="showSuppliers = !showSuppliers">{{ t(showSuppliers ? 'Hide suppliers' : 'Change supplier') }}</button>
            <button type="button" class="btn btn-outline" :disabled="busy || accountLoading || session.offline" @click="loadAccount">{{ t('Refresh') }}</button>
          </header>
          <nav class="buying-tabs" :aria-label="t('Buying sections')">
            <button type="button" :class="{ active: tab === 'account' }" :aria-pressed="tab === 'account'" :disabled="locked" @click="tab = 'account'">{{ t('Supplier account') }}</button>
            <button v-if="options.can_create_invoice" type="button" :class="{ active: tab === 'invoice' }" :aria-pressed="tab === 'invoice'" :disabled="locked" @click="tab = 'invoice'">{{ t('New purchase invoice') }}</button>
            <button v-if="options.can_create_invoice" type="button" :class="{ active: tab === 'returns' }" :aria-pressed="tab === 'returns'" :disabled="locked" @click="tab = 'returns'; detail = null">{{ t('Supplier returns') }}</button>
          </nav>

          <section v-if="tab !== 'invoice'" class="card account-panel" :aria-busy="accountLoading">
            <ProcessingProgress v-if="accountLoading" class="buying-message" :label="t('')" />
            <template v-else-if="account">
              <p v-if="tab === 'returns'" class="account-note">{{ t('Select a purchase invoice below to return products and regain supplier credit.') }}</p>
              <div class="account-overview">
                <div><span class="muted">{{ t(account.balance < 0 ? 'Supplier credit balance' : 'Supplier balance') }}</span><strong>{{ account.balance == null ? t('Ledger access required') : showMoney(Math.abs(account.balance)) }}</strong><small class="muted">{{ t('Net ledger balance for this company, including credits and advances.') }}</small></div>
                <div><span class="muted">{{ t('Selected unpaid invoices') }}</span><strong>{{ showMoney(selectedTotal) }}</strong><small class="muted">{{ t('{count} selected', { count: selectedInvoices.length }) }}</small></div>
                <button v-if="options.can_pay" class="btn btn-primary" type="button" :disabled="locked || !payableSelection.length || session.offline" @click="openPayment">{{ t('Pay supplier') }}</button>
              </div>
              <p class="muted account-note">{{ t('Invoice balances can differ from the net ledger balance when credits or advances need reconciliation in ERPNext.') }}</p>

              <form v-if="showPayment" class="payment-form" @submit.prevent="paySupplier">
                <fieldset :disabled="locked || session.offline">
                  <div class="section-heading"><h3>{{ t('Supplier payment') }}</h3><button type="button" class="btn btn-outline" @click="showPayment = false">{{ t('Cancel') }}</button></div>
                  <p class="muted">{{ t('Allocate to the selected invoices, oldest first. Partial payments are supported.') }}</p>
                  <div class="form-grid">
                    <label>{{ t('Payment method') }}<select v-model="payment.method" @change="payment.mode = ''"><option>Cash</option><option>Bank Transfer</option><option>Cheque</option></select></label>
                    <label>{{ t('Pay from') }}<select v-model="payment.mode" required><option value="">{{ t('Select payment mode') }}</option><option v-for="mode in compatibleModes" :key="mode.name" :value="mode.name">{{ mode.name }} — {{ mode.account }}</option></select></label>
                    <label>{{ t('Payment amount') }} ({{ options.currency }})<input v-model="payment.amount" inputmode="decimal" required :aria-invalid="payment.amount !== '' && !paymentValid" /></label>
                    <label>{{ t('Payment date') }}<input v-model="payment.date" type="date" required /></label>
                    <label v-if="payment.method !== 'Cash'">{{ t(payment.method === 'Cheque' ? 'Cheque number' : 'Transfer reference') }}<input v-model="payment.reference" maxlength="140" required /></label>
                    <label v-if="payment.method !== 'Cash'">{{ t(payment.method === 'Cheque' ? 'Cheque date' : 'Transfer date') }}<input v-model="payment.referenceDate" type="date" required /></label>
                  </div>
                  <p v-if="!compatibleModes.length" class="buying-error buying-message">{{ t('Configure an enabled payment mode with a company-currency Cash or Bank account in ERPNext.') }}</p>
                  <p v-if="new Set(payableSelection.map((row) => row.credit_to)).size > 1" class="buying-error">{{ t('Select invoices on the same payable account, or make separate payments.') }}</p>
                  <p v-if="payment.method === 'Cheque'" class="muted">{{ t('This records an issued cheque. Clearance is tracked through ERPNext bank reconciliation.') }}</p>
                  <p v-if="payment.method === 'Cash'" class="muted">{{ t('This pays from the company cash account. If you take money from a till drawer, also record that withdrawal using Register → Cash out.') }}</p>
                  <p class="payment-review">{{ t('Payment') }}: <b>{{ showMoney(paymentAmount) }}</b> · {{ t('Remaining on selected invoices') }}: <b>{{ showMoney(Math.max(0, selectedTotal - paymentAmount)) }}</b></p>
                  <button class="btn btn-primary" type="submit" :disabled="!paymentValid">{{ t(busy ? 'Posting…' : 'Submit supplier payment') }}</button>
                </fieldset>
              </form>

              <div class="section-heading"><h3>{{ t('Unpaid purchase invoices') }}</h3><button type="button" class="btn btn-outline" :disabled="busy || !payableInvoices.length" @click="selectAll">{{ t(selectedInvoices.length ? 'Clear selection' : 'Select all') }}</button></div>
              <div v-if="account.open_invoices.length" class="buying-table-wrap">
                <table class="buying-table"><thead><tr><th>{{ t('Pay') }}</th><th>{{ t('Invoice') }}</th><th>{{ t('Date / due date') }}</th><th class="numeric">{{ t('Total') }}</th><th class="numeric">{{ t('Outstanding') }}</th></tr></thead><tbody>
                  <tr v-for="row in account.open_invoices" :key="row.name">
                    <td><input v-model="selectedInvoices" type="checkbox" :value="row.name" :disabled="locked || showPayment || row.currency !== options.currency" :aria-label="t('Select {name}', { name: row.name })" /></td>
                    <td><button class="invoice-link" type="button" :disabled="busy" @click="viewInvoice(row.name)">{{ row.name }}</button><small>{{ row.bill_no || t('No supplier reference') }}</small></td>
                    <td>{{ row.posting_date }}<small>{{ row.due_date }}</small></td><td class="numeric">{{ money(row.grand_total, row.currency) }}</td><td class="numeric"><strong>{{ money(row.outstanding_amount, row.currency) }}</strong></td>
                  </tr>
                </tbody></table>
              </div>
              <p v-else class="buying-empty">{{ t('No unpaid purchase invoices for this supplier.') }}</p>
              <div class="section-heading history-heading"><h3>{{ t('Purchase history') }}</h3><span class="muted">{{ t('50 invoices per page') }}</span></div>
              <div v-if="account.invoices.length" class="buying-table-wrap"><table class="buying-table"><thead><tr><th>{{ t('Invoice') }}</th><th>{{ t('Date') }}</th><th>{{ t('Status') }}</th><th class="numeric">{{ t('Total') }}</th></tr></thead><tbody>
                <tr v-for="row in account.invoices" :key="row.name"><td><button class="invoice-link" type="button" @click="viewInvoice(row.name)">{{ row.name }}</button><small>{{ row.bill_no }}</small></td><td>{{ row.posting_date }}</td><td>{{ t(row.status) }}</td><td class="numeric">{{ money(row.grand_total, row.currency) }}</td></tr>
              </tbody></table></div>
              <p v-else class="buying-empty">{{ t('No purchase invoices yet.') }}</p>
              <div class="history-pagination"><button type="button" class="btn btn-outline" :disabled="busy || historyStart === 0" @click="changePage(-50)">{{ t('Previous') }}</button><button type="button" class="btn btn-outline" :disabled="busy || account.invoices.length < 50" @click="changePage(50)">{{ t('Next') }}</button></div>
              <h3 class="history-heading">{{ t('Available supplier credits') }}</h3>
              <div v-if="account.credits?.length" class="buying-table-wrap"><table class="buying-table"><thead><tr><th>{{ t('Credit invoice') }}</th><th>{{ t('Date') }}</th><th class="numeric">{{ t('Available credit') }}</th><th>{{ t('Use credit') }}</th></tr></thead><tbody>
                <tr v-for="credit in account.credits" :key="credit.name"><td>{{ credit.name }}</td><td>{{ credit.posting_date }}</td><td class="numeric">{{ money(Math.abs(credit.outstanding_amount), credit.currency) }}</td><td><button v-if="options.can_apply_credit && credit.currency === options.currency" type="button" class="btn btn-outline" :disabled="locked || session.offline" @click="openCreditAllocation(credit)">{{ t('Apply to unpaid invoices') }}</button> <button v-if="options.can_pay && credit.currency === options.currency" type="button" class="btn btn-outline" :disabled="locked || session.offline" @click="openRefund(credit)">{{ t('Receive cash refund') }}</button></td></tr>
              </tbody></table></div>
              <p v-else class="buying-empty">{{ t('No supplier credit available for a cash refund.') }}</p>
              <form v-if="creditAllocation" class="payment-form" @submit.prevent="applyCredit">
                <fieldset :disabled="locked || session.offline">
                  <div class="section-heading"><h3>{{ t('Apply supplier credit') }}</h3><button class="btn btn-outline" type="button" @click="creditAllocation = null">{{ t('Cancel credit adjustment') }}</button></div>
                  <p>{{ creditAllocation.credit }} · {{ t('Available credit') }}: {{ showMoney(creditAllocation.available) }}</p>
                  <p class="muted">{{ t('Apply credit to invoices on the same payable account. Unused credit stays available for future purchases. This adjustment moves no cash and changes no stock.') }}</p>
                  <label>{{ t('Credit adjustment date') }}<input v-model="creditAllocation.date" type="date" :min="creditAllocation.minDate" required /></label>
                  <div v-for="row in creditAllocation.rows" :key="row.name" class="form-grid return-line">
                    <div><strong>{{ row.name }}</strong><p class="muted">{{ t('Outstanding') }}: {{ showMoney(row.outstanding) }}</p></div>
                    <label>{{ t('Credit amount for {name}', { name: row.name }) }}<input v-model="row.amount" type="number" min="0" :max="row.outstanding" step="any" /></label>
                  </div>
                  <p v-if="!creditAllocation.rows.length" class="muted">{{ t('No unpaid invoices on this credit’s payable account. Keep the credit for the next purchase.') }}</p>
                  <p>{{ t('Credit to apply') }}: <b>{{ showMoney(creditAllocationTotal) }}</b> · {{ t('Credit remaining') }}: <b>{{ showMoney(creditAllocation.available - creditAllocationTotal) }}</b></p>
                  <button class="btn btn-primary" type="submit" :disabled="!creditAllocationValid">{{ t('Confirm supplier credit adjustment') }}</button>
                </fieldset>
              </form>
              <h3 v-if="account.credit_adjustments?.length" class="history-heading">{{ t('Supplier credit adjustment history') }}</h3>
              <div v-if="account.credit_adjustments?.length" class="buying-table-wrap"><table class="buying-table"><thead><tr><th>{{ t('Adjustment') }}</th><th>{{ t('Date') }}</th><th>{{ t('Status') }}</th><th class="numeric">{{ t('Credit applied') }}</th></tr></thead><tbody>
                <tr v-for="row in account.credit_adjustments" :key="row.name"><td><button class="invoice-link" type="button" :disabled="locked" @click="viewCreditAdjustment(row.name)">{{ row.name }}</button></td><td>{{ row.posting_date }}</td><td>{{ t(row.docstatus === 1 ? 'Submitted' : 'Cancelled') }}</td><td class="numeric">{{ showMoney(row.total_debit) }}</td></tr>
              </tbody></table></div>
              <div v-if="creditAdjustmentDetail" class="return-review">
                <div class="section-heading"><h4>{{ creditAdjustmentDetail.name }}</h4><button class="btn btn-outline" type="button" @click="creditAdjustmentDetail = null">{{ t('Close adjustment') }}</button></div>
                <p>{{ t('Credit invoice') }}: {{ creditAdjustmentDetail.credit }}</p>
                <p v-for="row in creditAdjustmentDetail.allocations" :key="row.invoice">{{ row.invoice }}: {{ money(row.amount, creditAdjustmentDetail.currency) }}</p>
              </div>
              <form v-if="refund" class="payment-form" @submit.prevent="receiveRefund">
                <fieldset :disabled="locked || session.offline">
                  <div class="section-heading"><h3>{{ t('Receive supplier cash refund') }}</h3><button class="btn btn-outline" type="button" @click="refund = null">{{ t('Cancel refund') }}</button></div>
                  <p>{{ refund.invoice }} · {{ t('Available credit') }}: {{ showMoney(refund.available) }}</p>
                  <div class="form-grid">
                    <label>{{ t('Cash refund amount') }}<input v-model="refund.amount" type="number" min="0" :max="refund.available" step="any" required /></label>
                    <label>{{ t('Receive into cash account') }}<select v-model="refund.mode" required><option value="">{{ t('Select cash account') }}</option><option v-for="mode in cashRefundModes" :key="mode.name" :value="mode.name">{{ mode.name }} — {{ mode.account }}</option></select></label>
                    <label>{{ t('Refund date') }}<input v-model="refund.date" type="date" :min="refund.creditDate" required /></label>
                  </div>
                  <label v-if="session.registerSession && session.permissions.can_cash_in !== false" class="refund-drawer"><input v-model="refund.drawer" type="checkbox" />{{ t('Record this cash entering the current till drawer') }}</label>
                  <p class="muted">{{ t('Confirm only after receiving the cash. The receipt increases the chosen cash account and reduces this credit. Select the drawer option only when the money enters this till and the selected cash account matches its drawer.') }}</p>
                  <button class="btn btn-primary" type="submit" :disabled="!refundValid">{{ t('Confirm cash received') }}</button>
                </fieldset>
              </form>
              <h3 class="history-heading">{{ t('Recent supplier payments') }}</h3>
              <div v-if="account.payments.length" class="buying-table-wrap"><table class="buying-table"><thead><tr><th>{{ t('Payment') }}</th><th>{{ t('Method / reference') }}</th><th>{{ t('Date') }}</th><th class="numeric">{{ t('Amount') }}</th></tr></thead><tbody>
                <tr v-for="row in account.payments" :key="row.name"><td><a class="invoice-link" :href="documentUrl('payment-entry', row.name)" target="_blank" rel="noopener">{{ row.name }}</a><small>{{ t(row.payment_type) }}</small></td><td>{{ t(row.esafepos_supplier_payment_method || row.mode_of_payment) }}<small v-if="row.esafepos_supplier_payment_method">{{ row.mode_of_payment }}</small><small>{{ row.reference_no }} <span v-if="row.reference_date">({{ row.reference_date }})</span></small><small v-if="row.clearance_date">{{ t('Cleared') }}: {{ row.clearance_date }}</small></td><td>{{ row.posting_date }}</td><td class="numeric">{{ money(row.paid_amount, row.paid_from_account_currency) }}</td></tr>
              </tbody></table></div>
              <p v-else class="buying-empty">{{ t('No supplier payments to display.') }}</p>
            </template>
            <div v-else class="account-retry">
              <h3>{{ t('Supplier account could not be loaded') }}</h3>
              <p class="muted">{{ t('Try again to see balances and payments. You can still enter a new purchase invoice.') }}</p>
              <button type="button" class="btn btn-primary" :disabled="session.offline" @click="loadAccount">{{ t('Retry supplier account') }}</button>
            </div>
          </section>

          <form v-else class="purchase-layout" @submit.prevent="createInvoice">
            <fieldset class="card purchase-editor" :disabled="locked || session.offline">
              <h3>{{ t('Purchase invoice') }}</h3>
              <p class="muted">{{ t('Submitting receives these quantities into stock and adds the invoice to the supplier balance.') }}</p>
              <div class="form-grid">
                <label>{{ t('Supplier invoice number') }}<input v-model="draft.billNo" maxlength="140" /></label>
                <label>{{ t('Supplier invoice date') }}<input v-model="draft.billDate" type="date" /></label>
                <label>{{ t('Posting date') }}<input v-model="draft.postingDate" type="date" required /></label>
                <label>{{ t('Due date') }}<input v-model="draft.dueDate" type="date" :min="draft.postingDate" required /></label>
              </div>
              <label class="warehouse-field">{{ t('Receive into warehouse') }}<select v-model="draft.warehouse" required><option value="">{{ t('Select warehouse') }}</option><option v-for="warehouse in options.warehouses" :key="warehouse">{{ warehouse }}</option></select></label>
              <div class="item-entry-heading"><label for="buying-item-search">{{ t('Add items') }}</label><button v-if="options.can_create_item" ref="emergencyItemButton" class="btn btn-outline" type="button" @click="openEmergencyItem">{{ t('Emergency item entry') }}</button></div>
              <input id="buying-item-search" ref="itemSearch" v-model="itemQuery" :placeholder="t('Search purchase item name or code')" autocomplete="off" @input="searchItems" />
              <ProcessingProgress v-if="itemLoading" class="muted" :label="t('Searching…')" />
              <div v-if="itemResults.length" class="item-suggestions"><button v-for="item in itemResults" :key="item.name" type="button" @click="addItem(item)"><strong>{{ item.item_name }}</strong><small>{{ item.name }} · {{ item.stock_uom }}</small></button></div>
              <div v-else-if="itemSearched && !itemLoading" class="missing-item" role="status"><p class="muted">{{ t(options.can_create_item ? 'No matching items. Use emergency item entry to add a missing product.' : 'No matching items. Ask a user with item creation access to add the product.') }}</p><button v-if="options.can_create_item" class="btn btn-outline" type="button" @click="openEmergencyItem">{{ t('Create missing item') }}</button><small class="muted">{{ t('Use ERPNext for asset purchases.') }}</small></div>
              <div v-for="(line, index) in draft.items" :key="line.id || line.item_code" class="purchase-line">
                <div class="purchase-line-name"><strong>{{ line.item_name }}</strong><small>{{ line.item_code }} · {{ line.uom }}</small></div>
                <label>{{ t('Qty') }}<input v-model="line.qty" inputmode="decimal" required :aria-label="t('Quantity for {name}', { name: line.item_name })" /></label>
                <label>{{ t('Unit cost') }}<input v-model="line.rate" inputmode="decimal" required :aria-label="t('Unit cost for {name}', { name: line.item_name })" /></label>
                <label class="batch-field">{{ t('Supplier warranty (days from receipt)') }}<input v-model="line.supplier_warranty_days" type="number" min="0" max="36500" step="1" :placeholder="t('Use item default')" /></label>
                <label v-if="line.has_serial_no" class="batch-field">{{ t('Received serial numbers (one per line)') }}<textarea v-model="line.serial_no" rows="3" required /></label>
                <label v-if="line.has_batch_no" class="batch-field">{{ t('Batch number') }}<input v-model.trim="line.batch_no" required maxlength="140" /></label>
                <label v-if="line.has_batch_no" class="batch-field">{{ t('Manufacturing date') }}<input v-model="line.manufacturing_date" type="date" /></label>
                <label v-if="line.has_batch_no" class="batch-field">{{ t('Expiry date') }}<input v-model="line.expiry_date" type="date" :required="Boolean(line.has_expiry_date)" /></label>
                <strong class="line-amount">{{ showMoney(lineAmount(line)) }}</strong>
                <button class="remove-row" type="button" :aria-label="t('Remove {name}', { name: line.item_name })" @click="draft.items.splice(index, 1)">×</button>
              </div>
              <p class="muted account-note">{{ t('Expiry is required for expiry-tracked products. Configure batch, expiry and serial tracking on the item before receiving stock. Serial warranties are tracked for each received unit.') }}</p>
              <p v-if="!draft.items.length" class="buying-empty">{{ t('Search and add the products on the supplier invoice.') }}</p>
              <div class="section-heading costs-heading"><h3>{{ t('Additional costs') }}</h3><button type="button" class="btn btn-outline" @click="addCost">{{ t('Add cost') }}</button></div>
              <p class="muted">{{ t('Freight, handling or other supplier-billed costs increase the invoice total and are spread across stock items by value.') }}</p>
              <div v-for="(cost, index) in draft.costs" :key="cost.id" class="cost-row">
                <label>{{ t('Charge type') }}<select v-model="cost.kind" @change="cost.account = ''"><option value="valuation">{{ t('Stock valuation cost') }}</option><option value="tax">{{ t('Tax only') }}</option></select></label>
                <label>{{ t('Description') }}<input v-model="cost.description" required maxlength="140" :placeholder="t('e.g. Freight')" /></label>
                <label>{{ t(cost.kind === 'tax' ? 'Tax account' : 'Expense account') }}<select v-model="cost.account" required><option value="">{{ t('Select account') }}</option><option v-for="accountName in (cost.kind === 'tax' ? options.tax_accounts : options.cost_accounts)" :key="accountName">{{ accountName }}</option></select></label>
                <label>{{ t('Amount') }}<input v-model="cost.amount" inputmode="decimal" required /></label>
                <button class="remove-row" type="button" :aria-label="t('Remove cost {number}', { number: index + 1 })" @click="draft.costs.splice(index, 1)">×</button>
              </div>
              <p v-if="draft.costs.length && !options.cost_accounts.length" class="buying-error">{{ t('Create a company-currency expense account for these costs in ERPNext.') }}</p>
              <p class="muted">{{ t('Tax-only charges increase the payable without adding to stock valuation. Later costs or costs billed by another supplier use an ERPNext Landed Cost Voucher.') }}</p>
            </fieldset>
            <aside class="card purchase-summary">
              <h3>{{ t('Purchase summary') }}</h3>
              <dl><div><dt>{{ t('Items') }}</dt><dd>{{ showMoney(subtotal) }}</dd></div><div><dt>{{ t('Valuation costs') }}</dt><dd>{{ showMoney(valuationTotal) }}</dd></div><div v-if="additionalTotal !== valuationTotal"><dt>{{ t('Tax') }}</dt><dd>{{ showMoney(additionalTotal - valuationTotal) }}</dd></div><div class="summary-total"><dt>{{ t('Supplier payable') }}</dt><dd>{{ showMoney(subtotal + additionalTotal) }}</dd></div></dl>
              <p class="muted">{{ t('Each item’s receipt valuation includes its share of additional costs. Warehouse valuation follows the item’s ERPNext valuation method.') }}</p>
              <div v-if="valuationTotal && subtotal > 0" class="valuation-preview"><h4>{{ t('Estimated receipt cost per stock unit') }}</h4><div v-for="(line, index) in draft.items" :key="index"><span>{{ line.item_name }}</span><b>{{ showMoney((parseMoney(line.rate) || 0) * (1 + valuationTotal / subtotal)) }}</b></div></div>
              <p v-if="!invoiceValid && draft.items.length" class="buying-error">{{ t('Check the warehouse, dates, serial/batch details, positive quantities, unit costs and additional costs. Valuation costs require stock items only.') }}</p>
              <label v-if="options.can_apply_credit" class="refund-drawer"><input v-model="draft.useCredits" type="checkbox" :disabled="locked || session.offline" />{{ t('Apply available supplier credits to this purchase') }}</label>
              <p v-if="options.can_apply_credit" class="muted">{{ t('Available credits on this invoice’s payable account are applied oldest first when submitted. Any unused balance remains for future purchases. If adjustment fails, the purchase is not posted.') }}</p>
              <button class="btn btn-primary" type="submit" :disabled="!invoiceValid || locked || session.offline">{{ t(busy ? 'Posting…' : 'Submit purchase invoice') }}</button>
              <p class="muted">{{ t('The invoice is submitted immediately. Use Pay supplier to settle it in full or in part.') }}</p>
            </aside>
          </form>

          <Teleport to="body"><dialog ref="detailPanel" class="card invoice-detail supplier-return-dialog" :aria-label="t('Return products to supplier')" @cancel.prevent="closeInvoice"><template v-if="detail">
            <div class="section-heading"><div><h3>{{ detail.name }}</h3><p class="muted">{{ detail.posting_date }} · {{ detail.bill_no }}</p></div><button class="btn btn-outline" type="button" :disabled="locked" @click="closeInvoice">{{ t('Close details') }}</button></div>
            <div class="buying-table-wrap"><table class="buying-table"><thead><tr><th>{{ t('Item') }}</th><th class="numeric">{{ t('Qty') }}</th><th class="numeric">{{ t('Unit cost') }}</th><th class="numeric">{{ t('Receipt valuation / stock unit') }}</th></tr></thead><tbody><tr v-for="(row, index) in detail.items" :key="index"><td>{{ row.item_name }}<small>{{ row.item_code }}</small><small v-if="row.batch_no">{{ t('Batch number') }}: {{ row.batch_no }}</small><small v-if="row.serial_no">{{ t('Serial numbers') }}: {{ row.serial_no }}</small><small v-if="row.supplier_warranty_days != null">{{ t('Supplier warranty days') }}: {{ row.supplier_warranty_days }}</small></td><td class="numeric">{{ row.qty }} {{ row.uom }}</td><td class="numeric">{{ money(row.rate, detail.currency) }}</td><td class="numeric">{{ money(row.valuation_rate, detail.currency) }}</td></tr></tbody></table></div>
            <p v-for="(cost, index) in detail.costs" :key="index" class="detail-cost">{{ cost.description }} <b>{{ money(cost.amount, detail.currency) }}</b> <span class="muted">{{ t(cost.category) }}</span></p>
            <form v-if="options.can_create_invoice && detail.update_stock && !detail.is_return" class="payment-form" @submit.prevent="returnProducts">
              <fieldset :disabled="locked || session.offline">
                <h3>{{ t('Return products to supplier') }}</h3>
                <p class="muted">{{ t('Enter quantities for the products being returned. Submitting removes stock and creates supplier credit or reduces the amount owed. Review tax and freight credits before submitting. Receive supplier cash refunds from available credits below.') }}</p>
                <p v-if="error" class="buying-error" role="alert">{{ error }}</p>
                <div class="return-controls">
                  <label>{{ t('Return type') }}<select v-model="returnType"><option value="standard">{{ t('Supplier return and credit') }}</option><option v-if="detail.items.some(row => row.supplier_warranty_days > 0)" value="warranty">{{ t('Warranty return to supplier') }}</option></select></label>
                  <p v-if="returnType === 'warranty'" class="muted">{{ t('Return covered items for supplier credit. Coverage is checked on the return date. This does not track repair or replacement shipments.') }}</p>
                  <label>{{ t('Return date') }}<input v-model="returnDate" type="date" :min="detail.posting_date" required /></label>
                  <div v-for="(row, index) in returnRows" :key="row.name" class="form-grid return-line">
                    <label>{{ row.item_name }} — {{ t('Return quantity') }}<input v-model="row.qty" type="number" min="0" :max="detail.items[index].qty" step="any" /></label>
                    <label>{{ t('Batch number (if tracked)') }}<input v-model.trim="row.batch_no" /></label>
                    <label class="batch-field">{{ t('Returned serial numbers (one per line, if tracked)') }}<textarea v-model="row.serial_no" rows="2" /></label>
                  </div>
                  <div v-if="detail.costs.length" class="return-charges">
                    <h4>{{ t('Tax and freight credits') }}</h4>
                    <p class="muted">{{ t('Fixed charges default to the returned share of item value. Enter zero for non-refundable freight, or the amount agreed with the supplier. Percentage and inclusive taxes recalculate automatically.') }}</p>
                    <label v-for="charge in returnCharges" :key="charge.name">{{ charge.description }}
                      <input v-if="charge.charge_type === 'Actual'" v-model="charge.credit" type="number" min="0" :max="Math.abs(charge.amount)" step="any" :placeholder="t('Proportional credit')" />
                      <span v-else class="muted">{{ t('Calculated from original tax rules') }} ({{ charge.rate }}%)</span>
                    </label>
                  </div>
                  <button class="btn btn-outline" type="button" :disabled="!returnRows.some(row => positive(row.qty)) || !returnDate" @click="reviewReturn">{{ t('Review supplier return') }}</button>
                  <div v-if="returnReview" class="return-review" role="status">
                    <h4>{{ t('Supplier credit to create') }}: {{ money(Math.abs(returnReview.grand_total), returnReview.currency) }}</h4>
                    <p v-for="(charge, index) in returnReview.charges" :key="index">{{ charge.description }}: {{ money(Math.abs(charge.amount), returnReview.currency) }} · {{ t(charge.category) }}</p>
                    <p class="muted">{{ t('This creates a separate supplier credit. Receive cash against that credit, or leave it on the supplier account.') }}</p>
                  </div>
                  <button v-if="returnReview" class="btn btn-primary" type="submit">{{ t('Submit supplier return and credit') }}</button>
                </div>
              </fieldset>
            </form>
            <button class="btn btn-outline" type="button" :disabled="locked" @click="openBuyingDocument('Purchase Invoice', detail.name)">{{ t('View buying flow') }}</button>
            <a class="invoice-link" :href="documentUrl('purchase-invoice', detail.name)" target="_blank" rel="noopener">{{ t('Open in ERPNext') }}</a>
          </template></dialog></Teleport>
        </main>
        <div v-else class="card buying-empty choose-supplier">{{ t('Choose a supplier to view their balance or add a purchase invoice.') }}</div>
      </div>
    </template>
    <BuyingItemCreateDialog v-if="emergencyItem && allowed && options.can_create_item" :key="session.posProfile" :options="options" :initial-name="emergencyItem.name" :currency="options.currency" @created="addEmergencyItem" @close="closeEmergencyItem" @find="findSavedItem" />
  </section>
</template>

<script setup>
import ProcessingProgress from '../components/ProcessingProgress.vue'
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { call, OfflineError } from '../api'
import { money, parseMoney } from '../format'
import { newId } from '../offline'
import { useSessionStore } from '../stores/session'
import { t } from '../i18n'
import PurchaseInvoiceScanner from '../components/PurchaseInvoiceScanner.vue'
import BuyingItemCreateDialog from '../components/BuyingItemCreateDialog.vue'
import BuyingDocuments from '../components/BuyingDocuments.vue'

const session = useSessionStore()
const allowed = computed(() => session.settings.enable_buying && session.permissions.buying && !session.reportsOnly)
const options = ref({})
const scanOpen = ref(false)
const workspace = ref('suppliers')
const buyingDocuments = ref(null)
function toggleScanner() {
  if (buyingDocuments.value && !buyingDocuments.value.canLeave()) return
  scanOpen.value = !scanOpen.value
}
function changeWorkspace(value) {
  if (value === workspace.value || locked.value) return
  if (buyingDocuments.value && !buyingDocuments.value.canLeave()) return
  workspace.value = value
}
function openDocumentSupplier(row) {
  if (buyingDocuments.value && !buyingDocuments.value.canLeave()) return
  workspace.value = 'suppliers'
  if (supplier.value?.name === row.name) loadAccount()
  else selectSupplier(row)
}
async function openBuyingDocument(doctype, name) {
  changeWorkspace('documents')
  await nextTick()
  buyingDocuments.value?.openDocument(doctype, name)
}
const ready = ref(false)
const loading = ref(false)
const busy = ref(false)
const uncertain = ref(null)
const locked = computed(() => busy.value || Boolean(uncertain.value))
const error = ref('')
const success = ref('')
const suppliers = ref([])
const supplier = ref(null)
const supplierQuery = ref('')
const supplierLoading = ref(false)
const showSuppliers = ref(false)
const showNewSupplier = ref(false)
const newSupplier = ref({ name: '', group: '' })
const account = ref(null)
const accountLoading = ref(false)
const historyStart = ref(0)
const selectedInvoices = ref([])
const tab = ref('account')
const detail = ref(null)
const returnDate = ref('')
const returnType = ref('standard')
const returnRows = ref([])
const returnCharges = ref([])
const returnReview = ref(null)
const refund = ref(null)
const creditAllocation = ref(null)
const creditAdjustmentDetail = ref(null)
const creditAllocationTotal = computed(() => Math.round((creditAllocation.value?.rows || []).reduce((sum, row) => sum + (parseMoney(row.amount) || 0), 0) * 1e8) / 1e8)
const creditAllocationValid = computed(() => creditAllocation.value && creditAllocationTotal.value > 0 && creditAllocationTotal.value <= creditAllocation.value.available && creditAllocation.value.date >= creditAllocation.value.minDate && creditAllocation.value.rows.every(row => row.amount === '' || (parseMoney(row.amount) != null && parseMoney(row.amount) >= 0 && parseMoney(row.amount) <= row.outstanding)))
const cashRefundModes = computed(() => (options.value.payment_modes || []).filter(mode => mode.type === 'Cash'))
const refundValid = computed(() => refund.value && positive(refund.value.amount) && parseMoney(refund.value.amount) <= refund.value.available && refund.value.date >= refund.value.creditDate && cashRefundModes.value.some(mode => mode.name === refund.value.mode))
watch([returnRows, returnCharges, returnDate, returnType], () => { returnReview.value = null }, { deep: true })
const detailPanel = ref(null)
const showPayment = ref(false)
const payment = ref({ method: 'Cash', mode: '', amount: '', date: '', reference: '', referenceDate: '' })
const draft = ref({ items: [], costs: [], warehouse: '', billNo: '', billDate: '', postingDate: '', dueDate: '' })
const itemQuery = ref('')
const itemResults = ref([])
const itemLoading = ref(false)
const itemSearched = ref(false)
const emergencyItem = ref(null)
const emergencyItemButton = ref(null)
const itemSearch = ref(null)
let supplierTimer, itemTimer
let contextVersion = 0, accountVersion = 0, supplierVersion = 0, itemVersion = 0
const attempts = new Map()
const supplierDrafts = new Map()
const showMoney = (value) => money(value, options.value.currency || session.currency)
const documentUrl = (doctype, name) => `/app/${doctype}/${encodeURIComponent(name)}`
const positive = (value) => parseMoney(value) !== null && parseMoney(value) > 0
const validSerialLine = line => {
  if (!line.has_serial_no) return true
  const serials = String(line.serial_no || '').split(/\r?\n/).map(value => value.trim()).filter(Boolean)
  return serials.length === parseMoney(line.qty) && new Set(serials).size === serials.length
}
const lineAmount = (line) => (parseMoney(line.qty) || 0) * (parseMoney(line.rate) || 0)
const subtotal = computed(() => draft.value.items.reduce((sum, line) => sum + lineAmount(line), 0))
const additionalTotal = computed(() => draft.value.costs.reduce((sum, cost) => sum + (parseMoney(cost.amount) || 0), 0))
const valuationTotal = computed(() => draft.value.costs.filter(cost => cost.kind !== 'tax').reduce((sum, cost) => sum + (parseMoney(cost.amount) || 0), 0))
const invoiceValid = computed(() => Boolean(supplier.value && options.value.can_create_invoice && draft.value.items.length && draft.value.warehouse &&
  draft.value.postingDate && draft.value.dueDate >= draft.value.postingDate &&
  draft.value.items.every((line) => positive(line.qty) && positive(line.rate) && validSerialLine(line) && (line.supplier_warranty_days == null || line.supplier_warranty_days === '' || (Number.isInteger(Number(line.supplier_warranty_days)) && Number(line.supplier_warranty_days) >= 0 && Number(line.supplier_warranty_days) <= 36500)) && (!valuationTotal.value || line.is_stock_item) && (!line.has_batch_no || (line.batch_no?.trim() && (!line.has_expiry_date || line.expiry_date)))) &&
  draft.value.costs.every((cost) => cost.description.trim() && cost.account && positive(cost.amount))))
const payableInvoices = computed(() => (account.value?.open_invoices || []).filter((row) => row.currency === options.value.currency))
const payableSelection = computed(() => payableInvoices.value.filter((row) => selectedInvoices.value.includes(row.name)))
const selectedTotal = computed(() => payableSelection.value.reduce((sum, row) => sum + Number(row.outstanding_amount), 0))
const paymentAmount = computed(() => parseMoney(payment.value.amount) || 0)
const compatibleModes = computed(() => (options.value.payment_modes || []).filter((mode) => mode.type === (payment.value.method === 'Cash' ? 'Cash' : 'Bank')))
const paymentValid = computed(() => options.value.can_pay && positive(payment.value.amount) && paymentAmount.value <= selectedTotal.value + 1e-9 &&
  compatibleModes.value.some((mode) => mode.name === payment.value.mode) && payment.value.date &&
  payableSelection.value.length && new Set(payableSelection.value.map((row) => row.credit_to)).size === 1 &&
  payableSelection.value.every((row) => row.posting_date <= payment.value.date) &&
  (payment.value.method === 'Cash' || (payment.value.reference.trim() && payment.value.referenceDate)))

async function api(method, args = {}) {
  return call(`esafepos.api.buying.${method}`, { pos_profile: session.posProfile, ...args }, { timeout: 60000 })
}

function resetDraft() {
  draft.value = { items: [], costs: [], warehouse: options.value.warehouse || options.value.warehouses?.[0] || '',
    billNo: '', billDate: '', postingDate: options.value.today || '', dueDate: options.value.today || '', useCredits: false }
  itemResults.value = []; itemQuery.value = ''; itemSearched.value = false
}

async function initialize() {
  const version = ++contextVersion
  ++accountVersion; ++supplierVersion; ++itemVersion
  clearTimeout(supplierTimer); clearTimeout(itemTimer)
  supplier.value = null; account.value = null; detail.value = null; refund.value = null; creditAllocation.value = null; creditAdjustmentDetail.value = null; options.value = {}
  ready.value = false; loading.value = false; error.value = ''; success.value = ''
  uncertain.value = null
  scanOpen.value = false
  emergencyItem.value = null
  suppliers.value = []; supplierQuery.value = ''; selectedInvoices.value = []
  supplierDrafts.clear()
  showPayment.value = false; showNewSupplier.value = false; tab.value = 'account'; historyStart.value = 0
  resetDraft()
  if (!allowed.value || !session.posProfile || session.offline) return
  loading.value = true
  try {
    const setup = await api('options')
    if (version !== contextVersion) return
    options.value = setup; resetDraft(); ready.value = true
    await fetchSuppliers()
  } catch (e) { if (version === contextVersion) error.value = e.message }
  finally { if (version === contextVersion) loading.value = false }
}

async function fetchSuppliers(append = false) {
  const version = ++supplierVersion, context = contextVersion
  supplierLoading.value = true
  try {
    const rows = await api('search_suppliers', { search: supplierQuery.value, start: append ? suppliers.value.length : 0 })
    if (version === supplierVersion && context === contextVersion) suppliers.value = append ? [...suppliers.value, ...rows] : rows
  } catch (e) { if (version === supplierVersion && context === contextVersion) error.value = e.message }
  finally { if (version === supplierVersion) supplierLoading.value = false }
}
function searchSuppliers() { ++supplierVersion; clearTimeout(supplierTimer); supplierTimer = setTimeout(() => fetchSuppliers(), 220) }
function loadMoreSuppliers() { fetchSuppliers(true) }
function selectSupplier(row) {
  if (supplier.value?.name === row.name) { showSuppliers.value = false; return }
  if (supplier.value) supplierDrafts.set(supplier.value.name, JSON.parse(JSON.stringify(draft.value)))
  if (supplierDrafts.has(row.name)) draft.value = supplierDrafts.get(row.name)
  else resetDraft()
  supplier.value = row; showSuppliers.value = false; showNewSupplier.value = false
  account.value = null; detail.value = null; refund.value = null; creditAllocation.value = null; creditAdjustmentDetail.value = null; showPayment.value = false; selectedInvoices.value = []; historyStart.value = 0
  error.value = ''; success.value = ''; loadAccount()
}
async function loadAccount() {
  if (!supplier.value || session.offline) return
  const version = ++accountVersion, context = contextVersion
  accountLoading.value = true; error.value = ''
  try {
    const result = await api('supplier_account', { supplier: supplier.value.name, start: historyStart.value })
    if (version !== accountVersion || context !== contextVersion) return
    account.value = result
    selectedInvoices.value = selectedInvoices.value.filter((name) => result.open_invoices.some((row) => row.name === name))
  } catch (e) { if (version === accountVersion && context === contextVersion) { account.value = null; error.value = e.message } }
  finally { if (version === accountVersion) accountLoading.value = false }
}
function refresh() { if (!ready.value) initialize(); else loadAccount() }
function changePage(delta) { historyStart.value = Math.max(0, historyStart.value + delta); loadAccount() }
function selectAll() { if (!showPayment.value) selectedInvoices.value = selectedInvoices.value.length ? [] : payableInvoices.value.map((row) => row.name) }
function openPayment() {
  payment.value = { method: 'Cash', mode: options.value.payment_modes.find((mode) => mode.type === 'Cash')?.name || '',
    amount: String(selectedTotal.value), date: options.value.today, reference: '', referenceDate: options.value.today }
  showPayment.value = true
}

async function mutate(kind, method, payload, onSuccess) {
  if (busy.value || session.offline) return
  const context = contextVersion
  const fullPayload = { pos_profile: session.posProfile, ...payload }
  const signature = `${kind}:${JSON.stringify(fullPayload)}`
  if (!attempts.has(signature)) attempts.set(signature, newId())
  busy.value = true; error.value = ''; success.value = ''
  try {
    const result = await api(method, { ...payload, idempotency_key: attempts.get(signature) })
    if (context !== contextVersion) return
    attempts.delete(signature)
    await onSuccess(result)
  } catch (e) {
    if (context === contextVersion) {
      error.value = e.message
      if (e instanceof OfflineError) uncertain.value = { kind, method, payload, onSuccess }
    }
  }
  finally { busy.value = false }
}
async function retryPosting() {
  if (!uncertain.value || busy.value || session.offline) return
  const request = uncertain.value
  uncertain.value = null
  await mutate(request.kind, request.method, request.payload, request.onSuccess)
}
async function createSupplier() {
  await mutate('supplier', 'create_supplier', { supplier_name: newSupplier.value.name, supplier_group: newSupplier.value.group }, async (row) => {
    newSupplier.value = { name: '', group: '' }; selectSupplier(row); await fetchSuppliers()
    success.value = t('Supplier {name} created.', { name: row.supplier_name })
  })
}
async function createInvoice() {
  if (!invoiceValid.value) return
  await mutate('invoice', 'create_invoice', { supplier: supplier.value.name, warehouse: draft.value.warehouse,
    apply_available_credit: draft.value.useCredits ? 1 : 0, bill_no: draft.value.billNo, bill_date: draft.value.billDate || null, posting_date: draft.value.postingDate, due_date: draft.value.dueDate,
    items: draft.value.items.map((line) => ({ item_code: line.item_code, qty: parseMoney(line.qty), rate: parseMoney(line.rate), serial_no: line.serial_no, batch_no: line.batch_no, expiry_date: line.expiry_date, manufacturing_date: line.manufacturing_date, supplier_warranty_days: line.supplier_warranty_days === '' || line.supplier_warranty_days == null ? null : Number(line.supplier_warranty_days) })),
    costs: draft.value.costs.map((cost) => ({ description: cost.description, account: cost.account, amount: parseMoney(cost.amount), ...(cost.kind === 'tax' ? { kind: 'tax' } : {}) })) }, async (result) => {
    resetDraft(); tab.value = 'account'; historyStart.value = 0; await loadAccount()
    selectedInvoices.value = (result.outstanding_amount ?? 1) > 0 ? [result.name] : []
    success.value = t('Purchase invoice {name} submitted. Stock and supplier balance updated.', { name: result.name })
    if (result.credit_applied > 0) success.value += ' ' + t('Supplier credit applied: {amount}.', { amount: showMoney(result.credit_applied) })
  })
}
function returnPayload() {
  return { supplier: supplier.value.name, invoice: detail.value.name, posting_date: returnDate.value, return_type: returnType.value,
    items: returnRows.value.filter(row => positive(row.qty)).map(row => ({ name: row.name, qty: parseMoney(row.qty), serial_no: row.serial_no, batch_no: row.batch_no })),
    charges: returnCharges.value.filter(row => row.charge_type === 'Actual' && row.credit !== '').map(row => ({ name: row.name, amount: Number(row.credit) })) }
}
async function reviewReturn(event) {
  if (locked.value || session.offline || (event?.currentTarget && !event.currentTarget.closest('form').reportValidity())) return
  const context = contextVersion, original = detail.value?.name
  busy.value = true; error.value = ''; returnReview.value = null
  try {
    const review = await api('return_to_supplier', { ...returnPayload(), preview: 1, idempotency_key: newId() })
    if (context === contextVersion && original === detail.value?.name) returnReview.value = review
  } catch (e) { if (context === contextVersion) error.value = e.message }
  finally { busy.value = false }
}
async function returnProducts() {
  if (!returnReview.value || !detail.value) return
  await mutate('return', 'return_to_supplier', { ...returnPayload(), review_hash: returnReview.value.review_hash }, async result => {
    detailPanel.value?.close(); detail.value = null; returnReview.value = null; await loadAccount()
    success.value = t('Supplier return {name} submitted. Stock and supplier balance updated.', { name: result.name })
  })
}
function openCreditAllocation(credit) {
  refund.value = null; creditAdjustmentDetail.value = null
  let remaining = Math.abs(credit.outstanding_amount)
  const rows = (account.value?.open_invoices || []).filter(row => row.currency === options.value.currency && row.credit_to === credit.credit_to)
    .map(row => {
      const amount = Math.min(remaining, Number(row.outstanding_amount)); remaining -= amount
      return { name: row.name, outstanding: Number(row.outstanding_amount), date: row.posting_date, amount: amount > 0 ? String(amount) : '' }
    })
  const minDate = [credit.posting_date, ...rows.map(row => row.date)].sort().at(-1)
  creditAllocation.value = { credit: credit.name, available: Math.abs(credit.outstanding_amount), rows, minDate, date: [options.value.today, minDate].sort().at(-1) }
}
async function applyCredit() {
  if (!creditAllocationValid.value) return
  await mutate('supplier-credit', 'apply_supplier_credit', { supplier: supplier.value.name, credit: creditAllocation.value.credit,
    posting_date: creditAllocation.value.date, allocations: creditAllocation.value.rows.filter(row => positive(row.amount)).map(row => ({ name: row.name, amount: parseMoney(row.amount) })) }, async result => {
    creditAllocation.value = null; await loadAccount()
    success.value = t('Supplier credit adjustment {name} submitted. Invoice balances and available credit updated.', { name: result.name })
  })
}
async function viewCreditAdjustment(name) {
  const context = contextVersion, selectedSupplier = supplier.value?.name
  try {
    const result = await api('supplier_credit_adjustment_details', { name })
    if (context === contextVersion && selectedSupplier === supplier.value?.name) creditAdjustmentDetail.value = result
  } catch (e) { if (context === contextVersion) error.value = e.message }
}
function openRefund(credit) {
  creditAllocation.value = null
  refund.value = { invoice: credit.name, available: Math.abs(credit.outstanding_amount), amount: String(Math.abs(credit.outstanding_amount)),
    creditDate: credit.posting_date, date: options.value.today, mode: cashRefundModes.value[0]?.name || '', drawer: false }
}
async function receiveRefund() {
  if (!refundValid.value) return
  await mutate('supplier-refund', 'receive_supplier_refund', { supplier: supplier.value.name, invoice: refund.value.invoice,
    amount: parseMoney(refund.value.amount), mode_of_payment: refund.value.mode, posting_date: refund.value.date,
    register_session: refund.value.drawer ? session.registerSession?.name : null }, async result => {
    refund.value = null; await loadAccount()
    success.value = t('Supplier cash refund {name} received and credit updated.', { name: result.name })
  })
}
async function paySupplier() {
  if (!paymentValid.value) return
  await mutate('payment', 'pay_supplier', { supplier: supplier.value.name, invoices: selectedInvoices.value.map((name) => ({ name })),
    amount: paymentAmount.value, payment_method: payment.value.method, mode_of_payment: payment.value.mode, posting_date: payment.value.date,
    reference_no: payment.value.reference || null, reference_date: payment.value.method === 'Cash' ? null : payment.value.referenceDate }, async (result) => {
    showPayment.value = false; selectedInvoices.value = []; await loadAccount()
    success.value = t('Supplier payment {name} submitted.', { name: result.name })
  })
}
function searchItems() {
  const version = ++itemVersion, context = contextVersion
  clearTimeout(itemTimer); itemResults.value = []; itemSearched.value = false
  if (!itemQuery.value.trim()) { itemLoading.value = false; return }
  itemLoading.value = true
  itemTimer = setTimeout(async () => {
    try {
      const rows = await api('search_items', { search: itemQuery.value })
      if (version === itemVersion && context === contextVersion) { itemResults.value = rows; itemSearched.value = true }
    } catch (e) { if (version === itemVersion && context === contextVersion) error.value = e.message }
    finally { if (version === itemVersion) itemLoading.value = false }
  }, 220)
}
function addItem(item) {
  const line = draft.value.items.find((row) => row.item_code === item.name)
  if (line && !item.has_batch_no && !item.has_serial_no) line.qty = String((parseMoney(line.qty) || 0) + 1)
  else draft.value.items.push({ id: newId(), item_code: item.name, item_name: item.item_name, uom: item.stock_uom,
    supplier_warranty_days: item.esafepos_supplier_warranty_days ?? '', has_serial_no: item.has_serial_no, serial_no: '', has_batch_no: item.has_batch_no, has_expiry_date: item.has_expiry_date, batch_no: '', expiry_date: '', manufacturing_date: '', is_stock_item: item.is_stock_item, qty: '1', rate: item.last_purchase_rate > 0 ? String(item.last_purchase_rate) : '' })
  ++itemVersion; clearTimeout(itemTimer); itemQuery.value = ''; itemResults.value = []; itemSearched.value = false; itemLoading.value = false
}
function openEmergencyItem() {
  if (locked.value || session.offline || !options.value.can_create_item || !supplier.value) return
  emergencyItem.value = { name: itemQuery.value.trim() }
}
async function closeEmergencyItem() {
  emergencyItem.value = null
  await nextTick()
  emergencyItemButton.value?.focus()
}
async function addEmergencyItem({ item, qty, rate }) {
  addItem(item)
  const line = draft.value.items.find((row) => row.item_code === item.name)
  line.qty = String(qty); line.rate = String(rate)
  success.value = t('Item {name} created and added to the purchase draft.', { name: item.item_name })
  await closeEmergencyItem()
}
async function findSavedItem(code) {
  await closeEmergencyItem()
  itemQuery.value = code
  searchItems()
  itemSearch.value?.focus()
}
function addCost() { draft.value.costs.push({ id: newId(), kind: 'valuation', description: '', account: options.value.cost_accounts?.[0] || '', amount: '' }) }
function prepareSupplier(name) { showNewSupplier.value = true; showSuppliers.value = true; newSupplier.value.name = name || ''; nextTick(() => document.querySelector('.supplier-create input')?.focus()) }
function applyScan(result) {
  const existing = supplier.value?.name === result.supplier.name ? draft.value : supplierDrafts.get(result.supplier.name)
  if ((existing?.items.length || existing?.costs.length || existing?.billNo) && !window.confirm(t('Replace the existing purchase draft for this supplier with the checked scan?'))) return
  selectSupplier(result.supplier)
  draft.value = { ...draft.value, billNo: result.billNo, billDate: result.billDate, dueDate: result.dueDate || options.value.today,
    items: result.items.map(row => ({ ...row, id: newId() })), costs: result.costs.map(row => ({ ...row, id: newId() })) }
  scanOpen.value = false; workspace.value = 'suppliers'; tab.value = 'invoice'; success.value = t('Invoice draft filled. Check the warehouse and details before submitting.')
}
function closeInvoice() {
  if (locked.value) return
  detailPanel.value?.close()
  detail.value = null
}
watch(detail, value => { if (!value) detailPanel.value?.close() })
async function viewInvoice(name) {
  if (locked.value) return
  const context = contextVersion, selectedSupplier = supplier.value?.name
  try {
    const result = await api('invoice_details', { name })
    if (context === contextVersion && selectedSupplier === supplier.value?.name) { detail.value = result; returnType.value = 'standard'; returnCharges.value = result.costs.map(row => ({ ...row, credit: '' })); returnReview.value = null; returnDate.value = options.value.today; returnRows.value = result.items.map(row => ({ name: row.name, item_name: row.item_name, qty: '', serial_no: '', batch_no: row.batch_no || '' })); await nextTick(); detailPanel.value?.showModal() }
  } catch (e) { if (context === contextVersion) error.value = e.message }
}
watch(() => [session.posProfile, allowed.value], initialize, { immediate: true })
watch(() => session.offline, (offline) => { if (!offline) { if (!ready.value) initialize(); else loadAccount() } })
onUnmounted(() => { ++contextVersion; clearTimeout(supplierTimer); clearTimeout(itemTimer) })
</script>

<style scoped>
.supplier-return-dialog { width: min(960px, calc(100vw - 24px)); max-height: 90dvh; overflow: auto; box-sizing: border-box; margin: auto; color: var(--text); background: var(--card-bg); }
.supplier-return-dialog:not([open]) { display: none; }
.supplier-return-dialog::backdrop { background: rgba(0, 0, 0, 0.6); }
.buying-workspace-tabs { display: flex; gap: 8px; flex-wrap: wrap; }
.buying-workspace-tabs .btn { font-size: 13px; }
.buying-workspace { flex: 1; width: 100%; min-width: 0; height: 100%; min-height: 0; overflow: auto; box-sizing: border-box; padding: 20px; display: flex; flex-direction: column; gap: 16px; }
.account-retry { padding: 26px 12px; text-align: center; }
.buying-heading, .supplier-header, .section-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.buying-heading h1 { font-size: 24px; margin: 0; }
.buying-heading p { margin: 5px 0 0; }
.buying-heading-actions { display: flex; align-items: center; gap: 16px; }
.buying-heading-actions > span { font-size: 12px; text-align: end; line-height: 1.6; }
.buying-heading > span { text-align: end; font-size: 12px; line-height: 1.7; }
h2, h3, h4 { margin: 0; } h2 { font-size: 18px; } h3 { font-size: 15px; } h4 { font-size: 12px; }
.buying-layout { display: grid; grid-template-columns: 250px minmax(0, 1fr); gap: 18px; align-items: start; }
.supplier-directory { padding: 14px; position: sticky; top: 12px; }
.supplier-directory h2 { font-size: 15px; }
.supplier-directory .btn { font-size: 12px; padding: 7px 9px; }
.supplier-workspace { min-width: 0; }
.supplier-header { min-height: 50px; }
.supplier-header > div { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.supplier-header span { font-size: 12px; display: block; margin-top: 4px; }
.change-supplier { display: none; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 12px; font-weight: 600; min-width: 0; }
input:not([type='checkbox']), select { width: 100%; min-height: 42px; border: 1px solid var(--border); border-radius: 8px; background: var(--input-bg); color: var(--text); padding: 9px 10px; font: inherit; font-size: 13px; box-sizing: border-box; min-width: 0; }
input[type='checkbox'] { width: 19px; height: 19px; accent-color: var(--brand-dark); }
input:focus-visible, select:focus-visible, button:focus-visible, a:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
button:disabled { opacity: .55; cursor: default; }
fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
.supplier-search { margin-top: 16px; }
.supplier-list { margin-top: 12px; max-height: 64vh; overflow: auto; }
.supplier-row { display: grid; gap: 4px; width: 100%; text-align: start; padding: 13px 10px; border: 1px solid transparent; border-bottom-color: var(--border-subtle); color: var(--text); background: transparent; border-radius: 8px; cursor: pointer; overflow-wrap: anywhere; }
.supplier-row.selected { background: var(--surface-2); border-color: var(--border); }
small, .muted { color: var(--text-muted); }
.supplier-row small { font-size: 11px; }
.supplier-create { margin-top: 14px; padding-bottom: 14px; border-bottom: 1px solid var(--border); }
.supplier-create fieldset { display: grid; gap: 10px; }
.load-suppliers { width: 100%; margin-top: 10px; }
.buying-tabs { display: flex; flex-wrap: wrap; gap: 18px; margin: 14px 0; border-bottom: 1px solid var(--border); }
.buying-tabs button { border: 0; border-bottom: 2px solid transparent; padding: 10px 0; background: transparent; font: inherit; font-size: 13px; color: var(--text-muted); cursor: pointer; }
.buying-tabs .active { border-bottom-color: var(--brand); color: var(--brand-dark); font-weight: 700; }
.account-panel { padding: 20px; }
.account-overview { display: flex; align-items: center; gap: 32px; flex-wrap: wrap; }
.account-overview > div { flex: 1; min-width: 180px; display: grid; gap: 6px; }
.account-overview strong { font-size: 26px; font-weight: 700; letter-spacing: -.5px; font-variant-numeric: tabular-nums; }
.account-overview small { max-width: 300px; line-height: 1.5; }
.account-overview span { font-size: 12px; }
.account-note { font-size: 12px; line-height: 1.6; margin: 18px 0 24px; }
.buying-table-wrap { width: 100%; overflow: auto; margin-top: 12px; }
.buying-table { width: 100%; border-collapse: collapse; white-space: nowrap; font-size: 12px; }
.buying-table th { text-align: start; color: var(--text-muted); font-size: 11px; font-weight: 600; background: var(--surface-2); }
.buying-table th, .buying-table td { padding: 12px 10px; border-bottom: 1px solid var(--border-subtle); }
.buying-table small { display: block; margin-top: 4px; font-size: 11px; }
.buying-table .numeric { text-align: end; font-variant-numeric: tabular-nums; }
.invoice-link { border: 0; background: none; color: var(--brand-dark); padding: 0; font: inherit; font-weight: 600; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.history-heading { margin-top: 30px; }
.history-heading > span { font-size: 11px; }
.history-pagination { display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }
.buying-empty { padding: 24px 12px; color: var(--text-muted); text-align: center; line-height: 1.6; font-size: 13px; }
.choose-supplier { padding: 80px 20px; }
.buying-message { padding: 14px 16px; margin: 0; font-size: 13px; line-height: 1.6; }
.buying-message .btn { margin-inline-start: 10px; }
.buying-error { color: var(--red); }
.buying-message.buying-error { border-inline-start: 3px solid var(--red); background: var(--card-bg); }
.buying-success { border-inline-start: 3px solid var(--brand); background: var(--card-bg); }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.payment-form { padding: 18px; margin-bottom: 26px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; }
.payment-form p, .purchase-editor > p, .purchase-summary > p { font-size: 12px; line-height: 1.6; }
.payment-review { margin: 20px 0; }
.purchase-layout { display: grid; grid-template-columns: minmax(0, 1fr) 270px; gap: 16px; align-items: start; }
.purchase-editor, .purchase-summary { padding: 18px; }
.purchase-editor > .form-grid { margin-top: 20px; }
.warehouse-field { margin-top: 16px; }
.item-entry-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin: 16px 0 6px; }
.item-entry-heading .btn, .missing-item .btn { font-size: 12px; padding: 8px 10px; }
.missing-item { display: grid; justify-items: start; gap: 8px; margin-top: 12px; font-size: 12px; line-height: 1.6; }
.missing-item p { margin: 0; }
.item-suggestions { display: grid; max-height: 280px; overflow-y: auto; margin-top: 6px; border: 1px solid var(--border); border-radius: 8px; }
.item-suggestions button { display: grid; gap: 4px; text-align: start; background: var(--card-bg); color: var(--text); border: 0; border-bottom: 1px solid var(--border-subtle); padding: 12px; cursor: pointer; }
textarea { width: 100%; box-sizing: border-box; padding: 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--input-bg); color: var(--text); font: inherit; }
.return-charges { display: grid; gap: 12px; margin: 18px 0; }
.return-review { margin: 16px 0; padding: 14px; background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; }
.refund-drawer { flex-direction: row; align-items: center; margin: 18px 0; }
.return-line { margin: 16px 0; padding-bottom: 16px; border-bottom: 1px solid var(--border); }
.batch-field { grid-column: 1 / -1; }
.purchase-line { display: grid; grid-template-columns: minmax(0, 1fr) 65px 100px 90px 26px; gap: 10px; align-items: end; padding: 14px 0; border-bottom: 1px solid var(--border); }
.purchase-line-name { align-self: center; display: grid; gap: 5px; font-size: 13px; overflow-wrap: anywhere; }
.purchase-line-name small { font-size: 11px; }
.line-amount { font-size: 12px; align-self: center; text-align: end; padding-top: 16px; overflow-wrap: anywhere; }
.remove-row { height: 42px; background: none; border: 0; color: var(--red); font-size: 24px; cursor: pointer; padding: 0; }
.costs-heading { margin-top: 28px; }
.cost-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)) 26px; gap: 10px; align-items: end; margin: 16px 0; padding-bottom: 16px; border-bottom: 1px solid var(--border); }
.cost-row > .remove-row { grid-column: 3; grid-row: 1 / 3; align-self: center; }
.purchase-summary { position: sticky; top: 12px; }
.purchase-summary dl { margin: 18px 0; font-size: 13px; }
.purchase-summary dl > div { display: flex; justify-content: space-between; gap: 10px; padding: 12px 0; border-bottom: 1px solid var(--border); }
.purchase-summary dd { margin: 0; font-weight: 600; text-align: end; }
.summary-total { font-weight: 700; }
.purchase-summary > button { width: 100%; margin-top: 16px; min-height: 46px; }
.valuation-preview { padding-top: 12px; margin-top: 18px; border-top: 1px solid var(--border); }
.valuation-preview > div { display: flex; justify-content: space-between; gap: 8px; font-size: 11px; padding-top: 12px; }
.valuation-preview span { overflow-wrap: anywhere; }
.valuation-preview b { white-space: nowrap; }
.invoice-detail { padding: 20px; margin-top: 18px; }
.invoice-detail .section-heading p { font-size: 12px; margin-bottom: 0; }
.detail-cost { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12px; }
@media (max-width: 1250px) { .purchase-layout { grid-template-columns: minmax(0, 1fr); } .purchase-summary { position: static; } }
@media (max-width: 700px) { .buying-heading { align-items: flex-start; flex-direction: column; }.buying-heading-actions { width: 100%; justify-content: space-between; }.buying-heading-actions > span { text-align: start; }.cost-row > label:nth-child(3) { grid-column: 1; }.cost-row > .remove-row { grid-column: 2; grid-row: 1 / 5; } }
@media (max-width: 1000px) { .buying-layout { grid-template-columns: 210px minmax(0, 1fr); gap: 12px; } .account-overview { gap: 18px; } .purchase-line { grid-template-columns: minmax(0, 1fr) 65px 95px 26px; } .line-amount { grid-column: 1 / 4; text-align: start; padding: 0; } .purchase-line .remove-row { grid-column: 4; grid-row: 1 / 3; align-self: center; } .cost-row { grid-template-columns: 1fr 1fr 26px; } .cost-row > label:nth-child(3) { grid-column: 1 / 3; } .cost-row > button { grid-column: 3; grid-row: 1 / 3; align-self: center; } }
@media (max-width: 700px) { .buying-workspace-tabs { display: flex; gap: 8px; flex-wrap: wrap; }
.buying-workspace-tabs .btn { font-size: 13px; }
.buying-workspace { padding: 12px; gap: 12px; } .buying-heading h1 { font-size: 21px; } .buying-heading p { font-size: 12px; max-width: 250px; } .buying-layout { grid-template-columns: minmax(0, 1fr); } .supplier-directory { position: static; } .supplier-directory.has-selection { display: none; } .supplier-list { max-height: 300px; } .change-supplier { display: inline-flex; } .supplier-header { flex-wrap: wrap; } .supplier-header > div { flex-basis: 100%; } .account-panel, .purchase-editor, .purchase-summary, .invoice-detail { padding: 14px; } .account-overview > div { min-width: 140px; } .account-overview strong { font-size: 23px; } .account-overview > button { width: 100%; } .form-grid { gap: 12px; } .buying-tabs { gap: 16px; } .buying-tabs button { font-size: 12px; } .purchase-line { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 30px; gap: 12px; } .purchase-line-name { grid-column: 1 / 3; } .purchase-line label:not(.batch-field) { grid-row: 2; } .purchase-line .batch-field { grid-column: 1 / 3; } .purchase-line .remove-row { grid-column: 3; grid-row: 1 / 4; } .line-amount { grid-column: 1 / 3; } .cost-row { grid-template-columns: minmax(0, 1fr) 30px; } .cost-row > label, .cost-row > label:nth-child(3) { grid-column: 1; } .cost-row > button { grid-column: 2; grid-row: 1 / 4; } .buying-message .btn { margin: 10px 0 0; } .payment-form { padding: 12px; } }
</style>
