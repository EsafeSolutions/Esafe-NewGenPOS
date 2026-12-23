# Mobile dashboard

Open `/dashboard` on the same HTTPS website as the POS, or choose **Open mobile dashboard** in POS Insights. Sign in with the existing ERPNext account. The dashboard is a separate app from the till and does not open a register.

## Daily checks and sections

Use **Quick Check**, **Buying**, **Selling**, **Stock**, **Item check**, and **Accounting** at the top. The bottom bar has **Home**, **Search**, **POS**, and **More**. This app displays insights; use the existing POS or ERP tools to enter transactions or change valuations.

Choose a company or register and **Today**, **Yesterday**, **Last 7 days**, **This month**, or **Custom dates**. Presets use the ERP site's date. Company view includes permitted transactions entered in both POS and ERP, even without a POS register. **All POS + ERP / POS / ERP** uses recorded provenance, including POS Buying and B2B links. Register view includes only reliably linked documents; it never attributes records by owner or guesses a register.

Quick Check shows sales, returns, net sales, items sold, payment methods, trends, live stock, and a separate out-of-stock list. Buying adds purchases, purchase returns, suppliers, outstanding invoices, supplier payments and cheques given. Selling adds discounts, best sellers, customer collections, cheques received and permitted gross profit. Stock adds low stock, valuation, quantities sold/returned, and posted movements. Accounting shows current outstanding invoices, posted cash/bank balances, cheque lists and dated ledger entries.

Sales and purchases use submitted invoices and **exclude tax**. Returns are positive on their own tiles and subtract from net totals. Consolidated Sales Invoice copies are excluded; original POS invoices are retained. Payment methods show invoice tender after change; separate Payment Entries and payment journals appear under customer collections/supplier payments. Do not add these collections again to sales. Native purchase receipts are stock movements, not additional purchase invoices. Costs use the existing ERP-compatible ledger/bundle calculation and explicitly label estimated lines. Currency amounts use the company base values; cheque totals keep different currencies separate.

## Item check: cost, selling price and barcode search

Choose **Item check** and select a company or register. Enter at least two characters of the item name/code, or enter the exact barcode, then select **Check item** or press Enter. A connected USB/Bluetooth barcode scanner can type directly into the focused search field. **Scan barcode** opens the device camera where the secure browser supports BarcodeDetector; grant camera permission and point at a product barcode. If camera scanning is unavailable or denied, type the code or use a connected scanner. The camera stops when a code is found, the scanner closes or the page is left.

Each item shows its **selling price per stock unit** in company currency and current availability by accessible warehouse, including sales awaiting shift posting. **Stock cost** is the posted warehouse valuation per unit, not the last supplier purchase rate. Cost requires existing profit visibility and native Bin read access; other users can still see permitted selling prices and availability. Unpriced or unvalued/missing records are labeled rather than inventing a cost or price. Open **Warehouse & price list** to change the warehouse or choose a readable selling list; use **Load more items** for additional matches. Current checks ignore transaction dates and need an online connection. No stock, cost or item records can be edited here.

## Expand and analyze

Invoice lists include net amounts, tax-inclusive totals and status. Linked invoice numbers open the original ERP record for line items and supporting details, subject to the existing ERP permissions.

Every metric, chart and list has **Expand**. The full-page view includes a total, relevant chart, complete paginated records and filters. Use date ranges, exact customer/supplier selection (with suggestions), source, status and search; stock insights offer warehouses and ledger insights offer accounts. Click **Apply filters**. **Load more** continues beyond the first 20 records; the total covers all matches, not the displayed page. **Back** restores the overview filters and position. Browser history and hash URLs preserve filter state without storing reports in browser storage.

Balances explicitly labelled **Current** are not historical snapshots and ignore the reporting date range: stock, outstanding invoices, and cash/bank balances are current. Expand cash/bank to inspect the underlying posted entries; use **Posted accounting entries** for a date-limited ledger view. Company ledger balances cannot be attributed reliably to one register or POS/ERP source; select company scope and All POS + ERP for these panels.

## Live stock before shift closing

**Stock available now = recorded ERP quantity − POS quantities awaiting posting**, with returns handled using the existing ERPNext-version compatibility rules. Closing a shift reduces the recorded quantity and clears pending quantities, without subtracting twice. Stock reads use the existing consolidation lock; if closing is updating stock, retry after it finishes. Pending-query failures display an error rather than an overstated available balance.

Products without Bin rows are included as zero stock. **Out of stock** means live quantity at or below zero. **Low stock** uses the product's configured warehouse reorder level. Counts describe product/warehouse positions; incompatible stock units are never summed. Stock value and movements are posted figures and can lag open shifts. Source filters affect transactions, not shared warehouse balances.

## Received and issued cheques

Users who can read ERP Sales Invoices but not original POS Invoices see readable consolidated invoices by their ERP posting dates, with an explanatory notice. Users with original POS access see the original dated sales instead of those consolidated copies.

Selling shows **Cheques received**; Buying shows **Cheques given**; Accounting includes both. Sources include the customer cheque tracker, native Payment Entries, invoice cheque tenders and cheque payment journals. A tracker cheque and its linked clearance Payment Entry count once. POS consolidation copies do not duplicate tenders.

Expand to see the customer/supplier, reference, bank/account, amount/currency, cheque date, received/issued date, deposit date, clearance date, source and recorded status. The default date basis is **Cheque date**; switch to **Received date**, **Issued date**, or **Cleared date**. Due Today, Upcoming and Past Date apply to still-pending cheques within the selected range. Choose a range including future dates when looking ahead.

A past cheque date never means cleared. Invoice tenders without tracking say **Clearance not recorded**. Missing dates stay visible as **Not recorded**; timing shortcuts exclude undated cheques. Some ERP records do not store deposit/clearance history, so it is not invented. Native cheque methods are recognized by their recorded POS supplier method or cheque/check-labelled bank mode; configure cheque payment modes clearly. Cash and bank are posted ledger balances and can already include uncleared cheques. Pending cheque amounts are shown separately and are not added to these balances.

## Help and installation

### Stock selling value and Accounting profit

**Stock selling value** appears in Quick Check and Stock. Select a readable, enabled selling price list using **Stock selling price list**. The default comes from the chosen register or Selling Settings; a single available list is selected automatically when no configured default is available. If multiple lists exist without a valid default, choose one explicitly.

The calculation is **max(live available stock, 0) × today's generic stock-unit selling price**, summed across the accessible product/warehouse positions. It reuses the inventory price lookup, including valid dates, stock UOM, generic-price restrictions and company-currency conversion. Customer/batch-specific or pack-only prices are not substituted. Missing prices or exchange rates are listed and excluded; partial totals are labelled. If nothing can be priced, the value is unavailable rather than a misleading zero. This potential selling value differs from posted stock cost, excludes future discounts and does not add tax; a tax-inclusive list retains its included tax. Pricing runs after releasing the closing lock.

Accounting adds **Income**, **Cost of goods sold**, **Other expenses**, **Gross profit · posted**, **Net profit · posted**, and **Expenses by account**. These use the selected date range and native account classifications. Income is credit minus debit on Profit and Loss income accounts; costs and expenses are debit minus credit on Profit and Loss expense accounts. Other expenses excludes accounts marked **Cost of Goods Sold**. Net profit is income minus both expense groups; losses stay negative. Opening entries and Period Closing Vouchers are excluded from these calculations. Receivables, payables and cash/bank retain their existing current-balance meaning.

Expand profit to inspect each positive/negative ledger contribution; expand expenses for the underlying entries or grouped account totals. Date, party, search and account filters apply. Profit totals require existing profit access and native Account/GL read permissions; expense reporting requires native Account/GL access. These company-wide figures require **All POS + ERP**, and unposted open shifts may be pending. No financial or pricing documents are changed. Built-in guides include dedicated selling-value and profit/expense topics.

**Learn how to use this dashboard** is available on every overview and expanded page and under **More**. Guides explain all five sections, filters, POS/ERP sources, stock timing, cheque dates and installation. **Start guided tour** provides five replayable steps; it is dismissible and does not require extra cashier privileges.

Choose **More → Install dashboard** in a supported browser. Android/Chrome can show its install prompt; on iPhone, open the page in Safari and choose **Share → Add to Home Screen → Add**. The installed dashboard opens independently from ESAFE POS. Browser installation support varies; HTTPS is required on a deployed site. Frappe 13 lacks the root service-worker renderer hook, so worker-dependent installation is not guaranteed there.

Each section checks existing POS capabilities and native document permissions independently. Company and transaction lists honor native user/row permissions. Stock requires stock-view, Item and Warehouse read; costs additionally require profit access. Accounting requires GL read. Unauthorized sections and costs are omitted. This feature adds no roles or DocTypes. Reports require a connection and refresh every 30 seconds while visible, on return and manually; automatic refresh pauses during filter editing or an open guide. Expanded refresh retains the loaded page depth. Errors replace stale figures. No dashboard responses or authenticated HTML are saved in service-worker caches or browser storage. Very broad scans above 50,000 records fail explicitly; narrow the relevant scope rather than interpreting partial totals.

## Build and verify

`cd frontend` then `npm run build` builds the till and the separate dashboard entry into the committed `esafepos/public/pos/` assets. Deploy the updated Frappe app normally; this source change does not deploy a live site.

Run `python -m unittest esafepos.api.test_dashboard esafepos.api.test_dashboard_data` for scope, reconciliation, currency, cheque and stock checks. `cd frontend` then `node dashboard-preview.mjs` starts a local server on a printed available port using explicitly synthetic QA data. `/dashboard?empty`, `?denied` and `?expired` exercise empty, restricted and expired-session states. This fixture is not served by the production app. Browser screenshots and visual comparison notes are in `docs/screenshots/dashboard/`. Real ERPNext integration, physical-device installation and target-site data reconciliation remain deployment checks.

## Shared POS themes (v8.0.30)

Choose **Theme** in Dashboard → More. Options match POS: Green glass, Lime glass, Blue and white, Bright white and Metal black. The choice applies across POS and these apps on the same store website/browser, synchronizes between open tabs and is restored after reload. Customer Display continues to follow the terminal’s POS theme. It is a device/browser preference, not a server-wide setting.
