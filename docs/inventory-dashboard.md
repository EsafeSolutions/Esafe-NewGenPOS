# Inventory dashboard and app

Open **POS → Items & stock → Inventory dashboard** or `/inventory-dashboard` on the same website. **Open inventory app** opens the standalone page. **Install app** offers browser installation; on iPhone use Safari → Share → Add to Home Screen. HTTPS and a supported browser are required for deployed installation. Frappe 13 does not provide the root-worker renderer hook, so worker-dependent installation is not guaranteed there.

The standalone app includes item checks and warehouse management alongside the shared POS valuation component and APIs. Inventory information and valuation changes need a live connection; no reports, costs, authenticated HTML or pending stock writes are persisted in the browser. This is a web app, not an APK.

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

## Item checks and quantity additions (v8.0.26)

Open Settings → Apps → Inventory or /inventory-dashboard. The app starts on Item check & quantities: search by name/code, enter a scanner barcode or use the supported device camera. Images appear when stored on the item. Prices are stock-unit selling prices and posted warehouse cost, not latest purchase cost. Use Valuation & movements for the existing cost tools.

Manage quantity opens posted quantities for accessible warehouses. Enter a positive quantity to add, an optional valuation rate and a reason, then confirm. This creates a submitted native Stock Reconciliation; the displayed new quantity is current posted quantity plus the addition. Managers need stock ledger read and existing stock adjustment permissions. Serial/batch stock, approval workflows and unposted shifts retain their existing restrictions. Refresh after a stale-stock error. This online-only app does not queue inventory changes offline.

## Phone navigation, installation and warehouses (v8.0.28)

Use the bottom buttons for **Items**, **Warehouses** and **Valuation**. The hamburger menu contains the same destinations, other workspaces and installation. The browser installation prompt is offered when supported. On Android, use Chrome → Install app or Add to Home Screen; on iPhone, open the store address in Safari → Share → Add to Home Screen. Installed state follows standalone mode or the app-installed browser event. The home-screen icon is a package. Current inventory data and writes require an internet connection and your store login.

In **Warehouses**, choose an outlet and search warehouse names. Both enabled and disabled company locations are listed. **Check stock** shows paginated posted stock and reserved quantities, item images when present, cost per stock unit and stock value. Groups cannot hold stock and remain managed in ERPNext. Item checks on the Items screen can select any accessible enabled warehouse in the outlet company.

**Enable warehouse** and **Disable warehouse** require manager and native Warehouse write permission. Review and confirm before saving. Disabling is blocked until stock/reservations/orders are resolved, enabled POS outlets are reassigned and pending POS sales are closed. No warehouse or historical ledger is deleted. Native ERPNext validation remains authoritative; refresh after a warehouse-changed error. The app uses APIs on the same store website with existing authentication; it does not ask for or store an external store password.

## Full Items & Stock tools (v8.0.29)

Open **Tools** from the bottom bar or hamburger menu, then choose an outlet. **Items & prices** is the existing POS item editor: create an item, then attach an image from your device or a direct HTTPS link; edit its name, category, brand, description, disabled/sales/purchase flags, barcodes, selling units and selling-list prices. Save explicitly. Save item changes before editing the buying-price or automatic-discount panel below the form.

**Buying price** saves the current generic, non-expiring Item Price in an accessible buying-only list, per stock unit and in the displayed list currency. Shared buying lists affect every outlet using that list. It does not change warehouse valuation or old purchase invoices. Dated future, supplier-specific and batch-specific prices remain managed in ERPNext; duplicate current standing prices require review. Native Item Price permissions and the configured item-price capability apply. Refresh after a concurrent-price error.

**Automatic item discounts** creates a Simple Discount POS Promotion for this item, selected outlet and its company. Choose Percentage, Amount or Fixed Price, with optional dates. Rules require no coupon, apply to all customers and do not stack. Existing promotion priorities and currency behavior remain authoritative. Matching simple rules can be enabled/disabled with native write permission. Broad, complex or other-outlet promotions remain in Settings → Promotions. Refresh tills before relying on newly created rules.

**Stock & transfers** provides the existing warehouse quantities, Material Receipts, transfers, adjustments and ledger movements. **Variants**, **Expiry** and **Stock count** expose the same tools as POS Items & Stock when permitted. Valuation stays on the bottom navigation. Item editing state remains mounted while switching tool tabs; changing outlet or refreshing access resets it. The standalone app does not open a register, cache a selling catalogue, or enqueue stock changes as offline sales. Existing stock-count drafts and receipt/transfer request recovery identifiers keep their established local-storage behavior.

## Shared POS themes (v8.0.30)

Choose **Theme** in the Inventory hamburger menu. Options match POS: Green glass, Lime glass, Blue and white, Bright white and Metal black. The choice applies across POS and these apps on the same store website/browser, synchronizes between open tabs and is restored after reload. Customer Display continues to follow the terminal’s POS theme. It is a device/browser preference, not a server-wide setting.
