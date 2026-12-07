# Resolve selling-price and valuation failures in POS

Managers can use **Settings → Selling → Selling rules → Allow selling below valuation and buying rate**, or open **Register → failed closing → Resolve price or valuation issue**. The same recovery panel is available on the previous-shift warning, failed ERPNext days, and failed shift history entries.

## Allow or prevent selling below cost

Both controls edit ERPNext's native **Selling Settings → Validate selling price for Item against purchase or valuation rate** for **all companies and outlets on the site**. In Settings, **Allow selling below valuation and buying rate → On** disables native validation; **Off** enables it. Save with **Save selling rule**. The server checks concurrent changes and records the action in the POS audit log.

The failed-closing panel retains the validation-oriented checkbox and **Save validation setting** button:

- **On:** ERPNext enforces its native purchase/valuation price floor.
- **Off:** ERPNext permits below-cost selling. This does not change existing selling prices, valuations or submitted invoices.

Access requires POS manager status plus native Selling Settings read/write permissions. There is no automatic role grant. After saving, use **Check and retry closing**; the existing saved drawer counts are retained.

## Stop automatic price updates

**Settings → Selling → Selling rules → Automatic item price updates** controls ERPNext **Stock Settings → Update existing Price List Rate**. Set it **Off** and press **Save price update setting** to stop transaction rates from overwriting standing Item Price rates. Off is recommended when discounts or negotiated sale rates should not become future selling prices. The UI reads the real saved setting and does not change it merely by opening Settings.

This is separate from below-cost validation. It applies to all companies/outlets and requires manager status plus native Stock Settings read/write access. Saves check concurrent edits, use normal document validation, clear native cache and write the audit log. Other Stock Settings remain unchanged. If **Auto insert Item Price if missing** is on, new missing prices may still be created; a note makes that distinction explicit. Existing overwritten prices are not restored automatically. This change does not change the live site's setting until deployed and explicitly saved.

## Correct an incorrect valuation

Use this flow only when accounts have verified that the recorded stock cost is wrong. It must not be used to reduce a correct cost just to pass the selling-price check. A last-purchase-rate refusal may require correction of its source purchase record instead.

1. Open the failed shift's **Resolve price or valuation issue** panel.
2. Select the item and warehouse from that shift's accessible, unposted POS sales.
3. Press **Check historical valuation**. POS reads ERPNext's stock balance one second before the first affected sale. The preview shows that posting date/time, historical quantity and cost, stock unit, and lowest net selling price normalized to the stock unit.
4. Enter the verified **valuation per stock unit** and a reason. Review the stock-value difference.
5. Press **Create correction draft**. This creates a native **Stock Reconciliation**, preserving historical quantity, and adds the shift reference, valuation baseline and reason as comments. It does not post stock or accounting entries yet.
6. Review the draft via its ERPNext link or the POS summary, then press **Submit valuation correction**. Native validations and permissions apply. Sites with Stock Reconciliation workflows must approve/submit through ERPNext.
7. Allow any native stock/accounting reposting to complete, then press **Check and retry closing**. The normal register monitor shows whether consolidation succeeds or another cause remains.

POS requires manager status, outlet/session access, the **adjust stock** capability, item/warehouse access, and native Stock Reconciliation create access. Submission also requires native read/write/submit access. The server rechecks the source sale, historical quantity and valuation before posting, serializes against POS consolidation, and treats repeated submission of the same entry as already completed. Audit entries link the draft and submitted reconciliation. No stock quantity, valuation, ledger, price policy, or shift status is changed by simply opening the panel.

## Open the next shift while posting is pending

When the previous shift's count is saved but posting is pending, a manager can use **Continue with a new shift**, review the reason, then press **Allow next shift** in either the Sell opening prompt or Register. The manager needs close-register capability and native register/opening write access. After release, enter the new opening float and press **Open a new shift**. This creates a separate session; previous sales and counts are not moved.

Cashiers see **Previous shift saved — posting pending** instead of technical posting errors. Managers can expand **Manager posting details and repairs** for the original error, report and repair controls. Release queues another background posting attempt; it cannot supply missing costs, stock or accounting settings. Existing retry limits remain, so managers must repair unresolved records and retry closing. The old shift remains Closing until posting actually succeeds. An already-open session or unrelated native opening still prevents another opening. Wait if a consolidation worker currently holds the release lock.

## Get one report for ERPNext repairs

**Refresh issues** checks which products in accessible unposted sales are disabled now. An error shown under **Details for manager** is the saved result of a previous posting attempt; it may still name an item that has since been enabled or assigned a cost. The screen labels this history separately. After changing ERPNext records, use **Check and retry closing** to run posting validation again. Automatic retries pause after repeated failures, so refreshing the list alone will not finish the close.

Refreshing issues or enabling products also dismisses any previously generated repair report. Generate it again to obtain current findings rather than continuing to use an old report count.

In the failed shift panel, a manager can press **Generate ERPNext repair report**. The read-only scan covers every accessible unposted POS Invoice and packed bundle component in the shift, including returns. It shows all detected findings together, with source invoices and ERPNext links, instead of requiring a closing retry after each item repair.

The report distinguishes **setup blockers** (such as disabled products or invalid warehouses), **review findings** (possible missing costs, insufficient historical stock, below-cost selling or serial/batch issues), and **checks not completed** (for example, insufficient access or a failed stock lookup). Saved shift/day errors show what ERPNext actually rejected. Historical quantity and valuation are checked before each source invoice, and selling rates/quantities are normalized to stock units. Stock details require **View warehouse stock** and native Item/Warehouse read access; invoice visibility follows native permissions.

Use **Download repair report (CSV)** to give the full list to accounts or stock staff. It includes every finding regardless of the selected display filter, saved errors, scope, timestamp, currencies, source invoices, repair instructions and ERPNext links. This is a diagnostic work list, not an ERPNext Data Import template.

Open **Item** for a disabled product or verified fallback cost; open the original **POS Invoice** for transaction review; use **Stock Ledger** to trace missing incoming receipts or incorrect stock history. Complete any necessary native ERPNext approval/amendment/reconciliation workflow, regenerate the report, then use **Check and retry closing**.

The scan never saves costs or stock corrections. It does not simulate consolidation, accounting/tax rules, custom validations, serial/batch allocation, or this shift's unposted stock movements. A review finding is not proof of a posting failure, and an empty report is not a guarantee that closing will succeed. Inaccessible invoices are excluded. ERPNext's final posting validation remains authoritative.

## Cases that need ERPNext review

- No positive historical stock: review the original receipt/opening stock; this flow does not invent incoming quantities.
- Disabled, serial/batch tracked, non-stock and variant-template items need the native workflow.
- Mandatory inventory dimensions, locked accounting/stock periods, stock reservations, pending reposting, standard-cost restrictions and other native constraints can block creation/submission. The native error remains visible.
- A draft whose historical stock or valuation has changed must be reviewed in ERPNext. Drafts survive failed posting; repeated clicks do not automatically create or submit replacements.
- Updating a standing Item Price does not repair a price on an already-submitted sale.
- Corrections are backdated and can affect subsequent valuations and accounting. Review their impact with accounts; a new entry is not a guarantee that an unrelated closing failure is resolved.

## Modules and verification

`esafepos/api/closing_repairs.py` owns the narrow policy and reconciliation endpoints. `SellingPricePolicy.vue` is shared by POS Settings and `ClosingRepair.vue`; `ShiftClosingHelp.vue` hosts recovery for the register surfaces. `shiftHelp.js` distinguishes below-cost selling from missing valuation.

`esafepos/api/closing_report.py` provides the read-only repair report. `ClosingIssueReport.vue` renders its findings and exports CSV. Standalone report checks: `python -m unittest esafepos.api.test_closing_report`.

No new DocType, custom field, role or dependency is introduced. Deploy backend source and rebuilt `esafepos/public/pos/` assets together.

Checks: `python -m unittest esafepos.api.test_closing_repairs esafepos.test_closing_diagnostics esafepos.api.test_return_credit esafepos.api.test_credit_checkout esafepos.api.test_items_inventory`, `cd frontend && node closing-repairs-browser-check.mjs`, `node shift-help-browser-check.mjs`, and `npm run build`. Browser checks use simulated APIs and never modify a live site's settings or ledger. Desktop/mobile evidence is under `docs/screenshots/closing-repairs/`. Native stock/GL posting must still be verified on an ERPNext test site before production use.
