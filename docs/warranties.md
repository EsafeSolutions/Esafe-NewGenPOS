# Warranties in POS and B2B

Open **Warranties** from the POS menu, or **B2B → Warranties**. B2B automatically limits lookups and claims to the selected customer. A submitted receipt or B2B invoice also has **Warranty service**, which fills the original invoice number for lookup.

These tools use native ERPNext **Warranty Claim**, **Item**, **Serial No**, sales and return records. They cover individual serialized units. They do not create a second stock ledger, post repair charges, or send messages to customers/suppliers.

## Set up an item and receive stock

1. In **Items & stock → Item details**, select the item and open **Warranty settings** below its main editor. Save other item edits first.
2. Enable **Track each unit by serial number**, set **Customer warranty days**, **Supplier warranty days**, and the customer-facing terms. Zero means no warranty. Customer durations synchronize ERPNext's standard warranty period and the site's existing `warranty_days` field when present.
3. Configure tracking before receiving stock. ERPNext may reject changes to serial tracking after stock transactions. Existing untracked stock needs a reviewed native stock migration; these screens do not convert it automatically.
4. In **Buying → New purchase invoice**, scan/type one unique serial number per received stock unit. Batch-tracked serialized items additionally require their batch and applicable expiry dates. Simple serialized purchases are now supported; orders/receipt-linked purchasing, assets, templates, foreign-currency buying and supplier returns remain in ERPNext. OCR does not auto-match serial/batch goods; select them manually and record their tracking details.
5. Native Purchase Receipts and stock-updating Purchase Invoices capture the item default supplier duration on each Serial No, starting at receipt posting date. Material Receipts capture the duration/dates without a supplier. Transfers, purchase returns and non-stock-updating purchase invoices do not restart it. Receiving again does not overwrite an existing supplier warranty snapshot.

The warranty item panel is also reachable from a claim's **Item warranty settings** link. Serial purchases remain online, use the existing receiving idempotency controls, and post native stock/payables only when submitted.

## Sell and check coverage

Scan the unit's serial in POS, or enter serials on B2B sale/delivery rows. Submission records the item duration, terms, start and end on the native sales row. A standalone invoice starts at its posting date; an invoice linked to a Delivery Note inherits that delivery's recorded dates. POS consolidation inherits the original POS row's snapshot and keeps native Serial No warranty details aligned, so closing the shift or later changing an Item does not restart the warranty.

In **Warranties**, enter an exact **serial number or invoice number**, then choose **Find**. Results show the customer, source invoice, unit, customer coverage and supplier coverage where the user can read the Supplier. Coverage includes the expiry date, using the site's calendar. A unit already credited/returned cannot open another claim against that old sale; use its replacement/resale invoice instead.

Older invoices without a saved warranty snapshot are labelled **Historical estimate**. Their displayed dates use the currently configured duration and the old invoice date; verify original invoice terms before approving coverage. This warning is retained on the claim. Existing native claims without POS source metadata remain in ERPNext and are not automatically assigned to an outlet or invoice. An existing open native claim blocks duplicate intake for the same serial.

## Receive and manage a claim

Select **Receive claim**, describe the fault, and create the claim. Intake can record an out-of-warranty issue, but it does not authorize free service, a refund, or stock movement. One open claim per serial is allowed. Exact sale-row/serial membership, company, accessible source outlet and native document permissions are checked on the server.

The claim is owned by the handling outlet. Its stages are **Received**, **Diagnosing**, **Awaiting supplier**, **Repairing**, **Ready for collection**, **Closed**, and **Cancelled**. Enter the supplier's RMA/reference when following up with the supplier and keep assessment/resolution notes. Each save adds an attributed native comment and POS audit record, including reference changes. Use **Claim history** to review them; **Open claim in ERPNext** provides native attachments and other native support actions.

Closing requires an outcome (**Repaired**, **Replaced**, **Refunded**, or **Rejected**) and resolution notes. Cancelling also requires a reason. Closed/cancelled claims cannot be reopened through POS; create another claim for a later fault where the unit is still eligible. Native approval workflows make the POS claim actions read-only; use ERPNext to satisfy those workflows.

## Replacement policy: a new full warranty

For **Replaced**, first create/submit the original unit's return and the replacement customer's sale through the ordinary POS or B2B screens. Then link:

- The submitted return voucher containing the exact old serial, against the original sale (or its native consolidated invoice).
- The submitted replacement sale for the same customer, and a different replacement serial actually on that sale.

The replacement sale must be dated on or after claim intake. A replacement unit already returned or linked as another claim's replacement is rejected. Closing links both serials/documents and starts the replacement sale's **full recorded warranty duration from the replacement sale posting date**, as requested. It updates that sale row's warranty dates and native Serial No warranty details; the original claim's dates remain unchanged. This also applies when the replacement invoice originally inherited a delivery date.

For **Refunded**, link the submitted return/credit note. Customer repayment or credit-note settlement remains in the normal accounting/payment workflow; closing the claim does not pay money. Repaired/rejected claims do not create stock/accounting documents. Warranty intake itself is not a stock receipt: use authorized native stock documents for workshop custody, damaged/quarantine warehouses and supplier returns where required.

## Permissions, retries and deployment

Cashiers receive native Warranty Claim read/create and Serial No read permissions. The separate **Manage warranty claims** POS capability is closed by default except for managers; authorize intake staff in **Settings → Permissions → Who can do what**. Updating a claim additionally requires native Warranty Claim write. Managers receive read/create/write and native Serial No write for replacement updates. Replacement closure also requires write permission on the replacement invoice; all company/outlet/customer/source permissions still apply. Item warranty configuration requires native Item write. Supplier identity/dates/reference are hidden without Supplier read access.

The workspace is online only. A lost mutation response locks editing and offers **Check and retry saved request**, reusing the captured request identity. Replayed creation/action requests return the saved result, changed data cannot reuse an identity, serial row locks prevent concurrent duplicate intake, and claim updates compare the last loaded revision. Reload a claim when another user has changed it. Keep the screen open for uncertain-response recovery; after closing it, inspect the claim list/native documents before recreating work. Pending/stale outlet responses cannot overwrite a new outlet/customer context.

Deploy with the standard site migration (`bench --site <site> migrate`), restart the processes that cache hooks, and reload POS to refresh permissions/assets. Migration adds custom fields to native Item, Serial No, Warranty Claim and sales child tables; no new DocType is introduced. Existing invoices/claims are not silently backfilled. Run real receipt → sale → shift consolidation → claim → return/replacement tests on each deployed ERPNext version before production use.

Local verification: `python -m unittest esafepos.api.test_warranties esafepos.api.test_buying`, broader stock/sale/B2B regressions, and `cd frontend; npm run build`. `node warranty-check.mjs` exercises the real POS/B2B components with synthetic APIs, including a lost-response retry. Set `PLAYWRIGHT_MODULE` to a Playwright module URL if it is provided outside frontend dependencies. Screenshots: [POS desktop](screenshots/warranties/pos-desktop.png), [POS mobile](screenshots/warranties/pos-mobile.png), [B2B desktop](screenshots/warranties/b2b-desktop.png), [B2B mobile](screenshots/warranties/b2b-mobile.png). Local checks do not post to a live ERPNext stock ledger.
