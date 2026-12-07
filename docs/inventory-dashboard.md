# Inventory dashboard and app

Open **POS → Items & stock → Inventory dashboard** or `/inventory-dashboard` on the same website. **Open inventory app** opens the standalone page. **Install app** offers browser installation; on iPhone use Safari → Share → Add to Home Screen. HTTPS and a supported browser are required for deployed installation. Frappe 13 does not provide the root-worker renderer hook, so worker-dependent installation is not guaranteed there.

Both surfaces use the same component and APIs. Inventory information and valuation changes need a live connection; no reports, costs, authenticated HTML or pending stock writes are persisted in the browser. This is a web app, not an APK.

## Inventory and movements

Choose an assigned register, accessible warehouse, item name/code, valuation filter (all, zero, positive or negative) and positive/all stock. Apply filters to refresh. Each row is an item/warehouse Bin with posted quantity, stock unit, current valuation rate, recorded stock value and generic selling price in company currency. Disabled and tracked items remain visible for diagnosis. Items without a Bin are not included. The three summary figures apply to the current page of up to 50 rows, not the whole inventory. Next/Previous paginate the filtered results.

**Movement** shows posted Stock Ledger Entries for that item and warehouse: date/time, voucher, quantity change, running balance, valuation rate, stock-value change and running stock value. The initial period is the last 30 site-calendar days; choose a period up to one year and paginate older results. Unposted POS sales appear only after consolidation, and are not deducted from this dashboard's posted quantities.

## Manual and emergency valuations

Select warehouse rows and choose **Adjust selected**, or choose **Adjust all filtered**. A filtered batch is limited to 100 rows; larger matches require narrower filters or explicit page selection. The server rejects oversized matches rather than silently truncating them.

**Emergency valuation setup** sets positive-stock and zero-valuation filters and opens the adjustment panel if changes are permitted. Adjustments now default to **Last buying rate**. You can also choose **Percentage of selling price** (initially 70%, editable above zero up to 100%) or a positive manual valuation rate in company currency. Enter a reason, then **Preview adjustments**.

**Last buying rate** applies the exact latest positive submitted Purchase Invoice or Purchase Receipt net rate in the selected company. The source's `base_net_rate / conversion_factor` supplies company-currency cost per stock unit; a second currency conversion or percentage is not applied. Source documents are linked in the preview and recorded in the reconciliation comment. Read access to both purchase document types is required so a newer hidden invoice is not silently replaced with an older receipt. Returns, drafts/cancellations, future purchases, internal/free rows, invalid factors and mismatched stock units are excluded. Missing positive buying rates are skipped. Landed costs and valuation-only charges are not added to this net buying price. The global Item `last_purchase_rate` is not assumed to belong to the selected company. Submission rechecks the selected buying rates and source documents; changed sources require a fresh preview. This basis also works with **Force recovery for failed shift closing**.

Percentage estimates use today's generic, valid selling Item Price for the register's selling price list and the item's stock unit. Customer/supplier/batch prices, multipacks, alternate units, expired/future prices and disabled price lists are excluded. A foreign list price is converted using ERPNext's current selling exchange rate. Promotions, price books and negotiated sale prices are not used. Estimates are not purchase costs and are labelled as estimates.

Review each old/new rate, unchanged quantity and estimated stock-value difference before **Submit reconciliation**. Unsupported disabled, non-stock, template, serial/batch, nonpositive-stock, missing-price and unchanged rows are listed as skipped. Future-dated stock and Bin/ledger disagreement require review in ERPNext. For serial/batch items or a zero balance, correct the applicable receipt or tracking details in ERPNext.

Submission creates one native **Stock Reconciliation** for the batch, retaining each current ledger quantity and assigning the approved rates. ERPNext validates accounts, accounting periods and stock rules, and books any inventory-value difference to the configured difference account when perpetual inventory applies. This changes current warehouse valuation; it does not edit Item master default cost or repair historical invoice valuations. See [ERPNext Stock Reconciliation](https://docs.frappe.io/erpnext/stock-reconciliation).

### Force recovery for failed shift closing

If a current adjustment is blocked by unposted sales and those shifts cannot close because of valuation, enable **Force recovery for failed shift closing** in the adjustment panel. Enter the percentage/manual rate and reason, then preview again. Recovery finds the affected pending invoices and verifies that their shifts have failed closing or failed day posting. Ordinary working shifts do not qualify.

The server selects a common posting date/time one second before the earliest affected pending invoice. It reads the ledger quantities and valuation rates at that historical point; today's Bin quantities are not used as reconciliation quantities. Unrelated selected rows are skipped. The preview shows the historical date, affected shifts/invoices and historical quantities. Only positive, supported historical balances can be corrected. After reviewing, use **Submit failed-shift recovery**. This can change historical stock value, accounts and profit; native accounting freezes and approval rules still apply.

Submission repeats the failed-shift, pending-invoice, scope and historical-snapshot checks under the consolidation lock. It creates a native backdated valuation reconciliation instead of disabling the unposted-sales guard on a current-day count. After any ERPNext valuation repost finishes, retry closing the affected shifts. Recovery does not automatically close shifts or mark invoices posted.

## Permissions and integrity

Viewing requires the existing **View warehouse stock** and **See profit** capability decisions plus native Item, Warehouse and Bin read permissions and an accessible POS Profile. Ledger details require native Stock Ledger Entry read. Adjustments additionally require a manager, **Adjust warehouse stock**, native Stock Reconciliation create/submit and ledger read. Every API repeats these checks. Stock approval workflows must be completed in ERPNext.

Previews live on the server for 15 minutes and are bound to the signed-in user. Submission rechecks warehouse access, ledger identity, quantity, valuation and the chosen buying source or selling price/exchange rate. Open shifts with unposted affected goods block current-day adjustments; the explicit failed-shift recovery mode uses the historical process above. The POS consolidation lock and database row locks protect the submission. A deterministic reconciliation identity makes retrying the same preview safe after a timeout. A failed batch rolls back, and the native document comment records the reason, formula, individual changes, purchase provenance and any failed-shift recovery context. The optional POS audit log also records the action. No new DocType is added.

## Verification and deployment

Run `python -m unittest esafepos.api.test_inventory_dashboard esafepos.api.test_items_inventory esafepos.api.test_inventory_receipts esafepos.api.test_closing_repairs esafepos.api.test_dashboard` and `cd frontend` then `npm run build`. The build emits committed POS, sales dashboard and inventory app assets.

`cd frontend` then `node inventory-preview.mjs` starts a synthetic local browser-QA server, with its available port printed to the terminal. It serves `/inventory-dashboard` and `/pos-inventory-fixture`; `?empty`, `?denied`, `?expired`, `?readonly` and `?stale` exercise failure/read-only states. All data and submissions are synthetic. Screenshots are in `docs/screenshots/inventory-dashboard/`.

Source implementation and local fixtures do not deploy or change real inventory. Native ERPNext integration and accounting defaults must be verified on the target bench, and actual home-screen installation should be checked on Android/iOS devices after deployment.
