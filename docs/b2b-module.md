# ESAFE B2B module

The **B2B** navigation entry opens a staff workspace at `/pos#/b2b`. Existing
`/pos#/invoices` bookmarks open its Invoices tab. Select a customer once, then
use Overview, Quotations, Sales Orders, Delivery Notes, Invoices, Payments,
Cheques and Customer Summary. Tabs follow feature switches and document access.

## Deploy and configure

1. Deploy the app and regenerated production frontend, then run `bench --site
   <site> migrate`. Reload the POS after migration. Migration creates the two
   operational DocTypes, document metadata, Delivery Notes setting, native
   permissions for managers, and the ESAFE B2B document/credit-note print formats.
2. Enable **ESAFE B2B module and Sales Invoices** in Settings → Modules & Features.
   Independently enable Quotations, Sales Orders, Delivery Notes, Customer
   balances, Customer payment collection and Cheque tracking as needed. New
   order/delivery/cheque switches retain their default-off values; upgrading
   does not silently enable them. B2B progress is independent of Sales Rep Mode.
3. Configure the POS Profile's company, company-currency selling price list,
   warehouse and Cash/Bank payment modes with valid company-currency accounts.
   Customers may supply their own company-currency price lists. Native customer,
   tax, payment-term, income-account and accounting-dimension defaults apply.
4. Review role permissions. Documents require their native read/create/write/
   submit/print/cancel/amend permissions. Collections additionally require
   **Take customer payments** and Payment Entry read/create/submit. Applying
   advances requires Payment Reconciliation write and source voucher write;
   legacy Journal Entry advances also require access to that journal. Clearing
   cheques requires Payment Entry write, Bank Clearance write and bank-account
   read; bouncing a cleared cheque requires Payment Entry cancel. Complete
   statements require GL Entry read. Setup grants the relevant native manager
   permissions, and ordinary cashiers do not receive general accounting access.
5. Pilot a complete workflow on staging and reconcile its stock, GL, customer
   outstanding, bank and register totals before enabling production users.

Existing POS checkout, its selected pricing engine, till Journal Entry
collections and historical records retain their original posting routes.

## Draft, submit, deliver and print

- Choose a customer and create a document in its tab. Use the existing customer
  creation dialog without changing the Sell cart's selected customer. Customer
  account and Edit customer open the existing customer workspace/native form.
- Add items by name/code. Choose selling UOM, quantity and warehouse. Rates use
  ERPNext pricing rules; a permitted manual rate can be reset. **Line discount**
  accepts a percentage or an amount **per selling unit**, after the native rate.
  Recalculate shows server-confirmed net/tax/total values.
- Use Details, Items, Payments, Address & Contact, Terms and Connections to review
  the document. Address/contact choices belong to the selected customer. Discount
  permissions, profile rate-change policy and existing approval limits apply.
  **Get discount approval** reuses the POS passcode/request policy. Requests need
  an open register under that policy; an approval used for a B2B draft is consumed
  against that draft, with its approved percentage retained for subsequent review.
- **Save draft** creates no submitted sale, payment or stock movement and never
  automatically prints. Reopen drafts from the list. **Submit** is separate and
  requires a saved, unchanged draft and its reviewed total.
- Continue submitted quotations into orders, orders into deliveries/invoices,
  and deliveries into invoices through native ERPNext mappings. Edit the mapped
  draft to deliver or bill a partial quantity. Native references and agreed
  source prices remain linked; ERPNext validates remaining quantities on posting.
- Invoices default to separate delivery. Explicitly select **Deliver stock with
  this invoice** for direct stock sales. A Delivery Note-backed invoice cannot
  move the stock again. Native Selling Settings requiring an order or delivery
  remain enforced. Service-only documents need no delivery stage.
- **Print** opens the native print view or uses the configured Esafe document
  printer. Native draft-print permissions/settings apply. ESAFE B2B formats show
  item discounts, rates, taxes and totals. A matching outlet print format takes
  precedence. Printer failure does not undo the document or trigger another sale.
- **Cancel and amend** uses native cancellation and `amended_from` history. Linked
  payments/deliveries and frozen periods can block it. Resolve those dependencies
  through the native workflow; B2B does not cascade-cancel them. Pending cheques
  aimed at a subsequently cancelled invoice need allocation review at clearance.

The Overview follows one connected sales chain, with icons and stage states.
Delivery and billing progress use native fulfilment/billing percentages. Direct
flows skip optional stages. Payment is complete only when the connected invoices
have no positive outstanding and no cheque is still awaiting clearance. Restricted
or truncated graphs cannot show full completion.

## Customer settlements and advances

In Payments, settle oldest invoices first or select invoices and enter exact
allocations. Add cash, bank transfer and cheque rows for split settlement. Review
the allocation, excess and pending-cheque totals before **Confirm settlement**.
Use **Customer deposit / advance** to receive money before an invoice, or receive
an advance from a submitted Sales Order. Keeping excess as an advance is explicit.

**Till collection** needs an open shift and today's date. Posted Payment Entries
enter that shift's existing payment tally exactly once. Advance allocation creates
no second cash movement. Pending cheques appear separately as custody records in
the register summary. Native cancellation of a till receipt is blocked after its
shift closes, preserving the closed shift's receipts.

**Back-office collection** posts into the configured company account without a
shift. Bank transfers require a reference and reference date. An entered reference
records the staff-confirmed receipt; it is not an automatic bank-feed verification.

**Apply advance** lists permitted native Payment Entry/Journal Entry advances.
Choose the amount and invoice allocations. Native Payment Reconciliation applies
the existing funds, including supported separate-advance accounts, without posting
another receipt. Different receivable accounts must be reconciled separately.
Existing POS clearing-journal debts remain available in the Customer account
workflow; the B2B invoice settlement selector lists ordinary Sales Invoices.

## Cheque dates and lifecycle

Cheque receipt requires a number, issuing bank, amount and cheque date. The
received date is separate. Future-dated cheques are supported. An active duplicate
bank/number for the same customer is rejected. Due-today, upcoming and overdue
filters operate on Received/Deposited cheques.

1. **Received:** operational custody only; no ledger effect or debt reduction.
2. **Deposit cheque:** record the actual deposit date; still no ledger effect.
3. **Clear cheque:** review current allocations and actual clearance date. The
   date cannot predate the cheque or deposit. B2B submits one native Payment Entry
   and updates clearance through the native Bank Clearance controller. Clearance
   is a back-office posting, so it does not change a previously closed shift.
4. **Mark bounced / Return / Cancel:** require a reason and valid transition/date.
   Before clearance these change custody only. Bouncing a cleared cheque cancels
   its Payment Entry using native permissions and dependency/period rules. A
   native cancellation outside B2B also cancels the associated cheque custody
   status. Bank charges remain separate native accounting entries.

Allocations shown on a pending cheque are intentions, not balance reservations.
If another payment settles the invoice first, clearing requires refreshed
allocations or explicit retention as an unallocated advance. Receipts distinguish
posted money, allocated advances, pending cheques and cancelled payments.

## Customer summary and limits

Customer Summary shows a selected-date-range party ledger with opening balance,
debits, credits, running balance and closing balance in company currency. Print/PDF
also includes current open invoices, permitted Payment Entry/Journal Entry
allocations and cheques awaiting clearance. Current balances/statuses carry a
refresh timestamp; the ledger date range and current open items are distinguished.
Pending cheques are excluded from ledger balances. Using actual party GL entries
avoids counting a consolidated POS sale a second time. Statements exceeding
10,000 ledger lines require a shorter date range.

The module creates/settles in company currency. Foreign-currency and POS
documents remain native ERPNext editing workflows; permitted foreign documents
can be viewed/printed. B2B does not queue financial mutations offline. Current
entries remain in the open editor for retry, and unsaved work blocks navigation,
refresh and automatic update. There is no customer login portal, payment gateway
or separate installment-scheduling feature in this release.

## Return an invoice item and use the credit

The workspace now includes a collapsible **B2B setup guide**, a guide in each
sales tab, separate payment/advance/credit guides, and a guide at both steps of
the return dialog. Open the question-mark guide row for instructions at the
current step. The controls below use native ERPNext credit notes and Payment
Reconciliation; there is no additional customer-credit ledger or cash refund.

### 1. Set up returns and credit allocation

1. Deploy the server and rebuilt frontend, run `bench --site <site> migrate`,
   restart and clear site caches, then reload POS. Migration installs the
   **ESAFE B2B Credit Note** print format and reloads the posting hooks. Existing
   customized print formats are retained. This upgrade adds no DocType or field.
2. Enable B2B, Customer balances and Customer payment collection. Configure the
   outlet/customer company, company currency and receivable account.
3. Give return operators **Return** capability plus native Sales Invoice
   read/create/submit permissions; source read and customer/outlet access are
   checked. To apply a credit note, also grant Take customer payments, native
   Payment Entry read/create/submit, Sales Invoice read/write, Payment
   Reconciliation write and Journal Entry create/submit. The native reconciler
   creates a Journal Entry for a credit allocation; the interface does not collect
   a cash/bank payment. Grant those accounting permissions only to the intended
   operators; no new automatic role grants are made by this change.
4. Review **restrict returns to window**, **return window days** and product
   return restrictions. An approved Return request can authorize an eligible
   restricted/late return. Enter its reference in the return form; submission
   checks and consumes the approval. Items marked never returnable stay blocked.
5. Linked credit creation that retains its own balance requires native
   `update_outstanding_for_self` support (ERPNext 14+). ERPNext 13 operators can
   reconcile already-existing standalone native credit notes through Payments,
   but must use their accountant's native return workflow for new returns. The
   B2B Return items action is hidden when reusable linked returns are unsupported.

### 2. Choose what came back

1. Select the customer, open **Invoices**, and open the submitted original invoice.
   Paid invoices can be returned too. Choose **Return items**.
2. Enter a positive quantity for each returned original line. The form shows
   invoiced and remaining quantities in that line's unit. Submitted returns from
   B2B and ERPNext are deducted, with unit conversion preserved; drafts do not
   reserve a quantity. Ambiguous legacy returns without an original line
   reference require native ERPNext review instead of guessing between prices.
3. Enter the actual return date and a reason. The date must be from the invoice
   date through today and must pass native fiscal-period rules.
4. For tracked goods, enter the serial numbers actually returned and the original
   batch. Native serial/batch validation and stock rules still apply. Add the
   approved Return request reference if the return policy requires it.
5. Select **Review credit**. Original discounted rates, unit conversion and native
   taxes determine the credit. Fixed invoice discounts/actual taxes are
   apportioned to the selected quantity before native total calculation.

### 3. Save, review and submit the credit note

1. Review the items, credit amount and stock message, then select **Save credit
   note draft**. This creates no credit balance, stock movement or payment.
2. The popup shows the produced credit note number, amount and **Submit** button.
   Review the saved credit note and choose **Submit**. Quantity availability,
   return policy, source/customer/company/currency/account, original rates/units,
   stock handling and native posting permissions are checked again. A lost
   acknowledgement can be retried to recover the same saved draft. Reopen a draft
   from Invoices if you leave it; detailed draft edits use **Open in ERPNext**.
3. Submission creates a native linked credit note with its own outstanding
   balance. It does not automatically allocate the credit to the original invoice
   or pay cash back. Zero-value item returns can move stock without creating
   spendable credit. Print/share/PDF/PNG use the credit-note title and original
   invoice reference; draft exports still follow native draft-print settings.
4. If the original invoice moved stock, its credit note receives it into the
   original line warehouse. If delivery was separate, this is a financial credit
   only: receive the physical goods through a return against the original
   **Delivery Note in ERPNext**. This prevents a second stock receipt.

### 4. Apply the credit to another invoice

1. Choose **Use credit note** in the popup after submission to open Payments
   with that credit selected. You can also open **Payments → Use credit note**.
   On the customer's next **Receive payment**, **Use available credit** shows
   their remaining credit and prepares allocation to the selected invoice or
   oldest invoices. Confirm **Apply credit note**, then collect any remaining
   invoice balance. Refresh balances if needed.
2. Select an available submitted credit note. Draft, cancelled, POS, foreign
   currency, used or inaccessible credits cannot be allocated here. The native
   reconciliation account determines availability; target invoices must use the
   same customer, company, company currency and receivable account.
3. Enter **Amount to apply**. Use oldest-first or **Selected invoices** and enter
   the exact amounts against the intended invoices. The total must fit both the
   available credit and each invoice's current outstanding balance. The interface
   shows **Credit remaining after allocation** before confirmation.
4. Click **Apply credit note** and review/print/share the allocation receipt.
   Only the allocated amount is consumed. For example, a LKR 1,000 credit can
   settle LKR 400 on another invoice, leaving LKR 600 available for later use.
   A paid original invoice keeps zero outstanding.
5. Check **Customer Summary**. Creating a credit reduces the customer's net debt;
   allocating it transfers outstanding between documents and does not give the
   customer a second credit. Native reconciliation/Journal Entry reversal is
   handled in ERPNext; allocation receipts record the original event, and current
   balances are authoritative after a reversal.

Returns and allocations require an online connection. Foreign-currency, POS,
consolidated POS or unsupported legacy returns remain native workflows. Native
workflow approvals, closed accounting periods and stock/serial/batch rules may
refuse posting; entries remain available for review/retry. A submitted credit
note with allocations must have its native reconciliation dependencies resolved
before native cancellation; B2B never cascades accounting cancellations.

Return/credit checks: `python -m unittest esafepos.api.test_b2b_returns` and
`cd frontend && node b2b-browser-check.mjs`. Browser fixtures cover a partial
return of a paid invoice, draft review/save/submit, lost-response recovery,
partial allocation to another invoice, unused-credit retention and no cash
collection. Native ledger, stock, tax/serial/batch posting and reversal require
target-site staging checks. Screenshots:
[return items](screenshots/b2b-returns/return-items-desktop.png),
[review](screenshots/b2b-returns/review-desktop.png),
[phone review](screenshots/b2b-returns/review-390.png),
[apply credit](screenshots/b2b-returns/apply-credit-desktop.png),
[allocation receipt](screenshots/b2b-returns/allocation-receipt-desktop.png).

## E-invoices, WhatsApp and customer files

Open a saved invoice and choose **Share e-invoice**, **Get PDF** or **Get image**
in its action bar. Quotations, orders and delivery notes have the same document
sharing/export controls. **Payments** provides **Share receipt** both on a grouped
settlement receipt and beside submitted native Payment Entries in recent receipts.
The sharing dialog supplies PDF and PNG downloads for receipts too.

The customer document includes merchant branding, customer/billing/delivery
details and tax IDs when recorded, item quantities/UOM, rates, line discounts,
additional discounts, taxes, rounding, payable total, invoice outstanding, terms
and notes. The separate customer account block shows current company-currency
outstanding, overdue invoices, credit and cheques awaiting clearance, with its
refresh time. The invoice balance keeps the receivable account's currency. The
account block is the customer's total for this company, including other invoices
and receipts; it is not an amount to add to the invoice. It follows the existing
**Customer balances** feature switch. Pending cheques remain separate from posted
payments. Receipt reference numbers, cheque dates/banks, allocations and current
native payment/cheque statuses are included. No stock warehouses, accounting
account names, internal approval data or complete customer ledger are published.

**WhatsApp** opens a prepared message with the customer link and balance. Staff
can edit the message/number first; a blank number lets WhatsApp choose a contact.
They review and send in WhatsApp. **Copy link** and the device **Share link…** are
also available. Customer messaging settings control the WhatsApp/image sharing
buttons. This path does not use the separately configured Meta API or create a
provider-delivery record.

For an attachment, prepare **Get PDF** or **Get image** first. The file downloads
and a ready **Share PDF…** / **Share image…** button appears when the tablet browser
supports native file sharing. Tap it, select WhatsApp in the device share sheet,
then select the customer and send. The browser cannot select the share-sheet app
or attach a file through a `wa.me` link. If file sharing is unavailable, use the
download link and attach the file manually. Native sharing requires HTTPS and a
supported browser ([Web Share documentation](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/share)).
Closing/cancelling a share sheet does not report a message as sent.

PDFs use Frappe's A4 PDF engine. PNGs contain the complete customer document at
twice its 794 px layout width, without editor controls. Very long documents can
exceed the bounded image/canvas limit; use their PDF or e-invoice link instead.
Every preparation refreshes document/balances; existing downloaded files and
messages are snapshots and do not update after another payment.

The public `/b2b-invoice` link lasts 30 days and includes a signed PDF download.
It refreshes balances/statuses when opened, requires no customer Desk login and
grants access only to this document and its customer/company balance summary.
Treat the link as customer financial information: anyone holding it can open
it until expiry. Document type, name, customer, company, outlet, expiry and balance
scope are signed. Cancellation, changed ownership/outlet or a disabled B2B module
invalidates access; a grouped receipt needs an active payment, cheque or advance
source. Drafts never have public links. Draft PDF/image export follows ERPNext
**Print Settings → Allow Print for Draft** and shows a Draft mark. Existing native
document/customer/outlet read and print permissions still apply to staff exports.

Deploy both server files and the rebuilt client, restart the app and clear the
site/website route cache so `/b2b-invoice` resolves. This sharing addition needs
no new fields, DocTypes, credentials or production dependency. The B2B module's
initial setup/migration requirements still apply. Check a submitted invoice and
receipt on the target ERPNext site, including its PDF engine, and finish a real
tablet WhatsApp file/link handoff after deployment.

Sharing checks: `python -m unittest esafepos.api.test_b2b_sharing
esafepos.api.test_b2b esafepos.test_digital_receipts esafepos.api.test_messaging`
and `cd frontend && node b2b-sharing-browser-check.mjs`. The standalone Python
template checks require Jinja2 in the test environment. The browser check uses
`PYTHON`, `PLAYWRIGHT_MODULE` and `CHROME_PATH` overrides when needed; it renders
the actual server template, downloads real PNGs and mocks native PDF engine/OS
share-sheet boundaries. No live messages or financial postings are performed.
Screenshots: [desktop sharing](screenshots/b2b-sharing/invoice-desktop.png),
[tablet](screenshots/b2b-sharing/invoice-768.png),
[phone](screenshots/b2b-sharing/invoice-390.png),
[receipt sharing](screenshots/b2b-sharing/receipt-desktop.png).

## Components and verification

`api/b2b.py` handles scoped native document editing/mapping and linked progress;
`api/b2b_payments.py` handles settlement, reconciliation and cheque transitions;
`api/b2b_returns.py` creates partial native credit-note previews/drafts, validates
submission from B2B/native Desk and consumes return approvals. The payment API
lists and reconciles credit notes separately from cash advances. `B2BReturnDialog`
guides selection/review, while `B2BHowTo` supplies setup and per-stage instructions.
`api/b2b_reports.py` reads the party ledger and prepares statement PDFs.
`api/b2b_sharing.py` authorizes customer exports, signs/verifies customer links,
reads fresh balances and prepares the shared HTML/PDF document; `www/b2b_invoice`
serves it publicly. `templates/print_formats/b2b_share.html` is the common public,
PDF and PNG content. `B2BShareDialog.vue` and `b2bSharing.js` provide WhatsApp link,
native file sharing and download handling without posting or automated sending.
`b2b_rules.py` contains standalone allocation, discount and progress rules.
`b2b_setup.py` installs metadata and print formats. `B2BView`,
`B2BDocumentEditor` and `B2BSettlementPanel` provide the interface.

`EsafePOS B2B Settlement` stores retry identity, receipt grouping and native
voucher references. `EsafePOS Customer Cheque` stores custody, intended allocations,
dates and transition history. Both are protected operational envelopes, not balance
ledgers. Native documents carry origin, retry/save hashes and approval snapshots;
Payment Entries additionally carry settlement and optional shift references.

Verified locally: 155 backend tests, including 40 B2B cases; B2B, discount,
checkout and Printing browser flows; Esafe orchestration checks; production build;
Python 3.7 grammar, schemas and frontend API references.

Checks: `python -m unittest esafepos.api.test_b2b`, relevant existing customer/
buying/pricing/discount/register suites, `cd frontend && node b2b-browser-check.mjs`,
shared checkout/printing regressions, production build, schema and Python 3.7 grammar.
Browser APIs/native document I/O are fixtures; live Frappe migrations, actual
accounting/stock posting, bank clearance/reversal and physical printing require
the staging-site check above.

Screenshots: [invoice desktop](screenshots/b2b/invoice-desktop.png),
[invoice phone](screenshots/b2b/invoice-390.png),
[settlement](screenshots/b2b/settlement-desktop.png),
[cheques](screenshots/b2b/cheques-desktop.png),
[sales process](screenshots/b2b/process-desktop.png),
[process phone](screenshots/b2b/process-mobile.png).


## Warranty service

Use **B2B → Warranties** for the selected customer, or **Warranty service** on a submitted invoice. The shared POS/B2B workspace looks up exact serials/invoices, records native Warranty Claims, tracks repairs and supplier references, and links submitted returns and replacement sales. Item warranty setup is available in Items & stock. Replacements receive a new full warranty from the replacement sale date. Native stock, credit-note and payment workflows remain separate from claim progress. See [setup, permissions, replacement rules and verification](warranties.md).
