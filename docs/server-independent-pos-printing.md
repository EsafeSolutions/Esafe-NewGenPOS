# Selling and Esafe printing when ERP compute stops

An already prepared till can continue cached selling, queue eligible sales and returns, and print local receipts through Esafe Printer Manager when ERP is disconnected, throttled or very slow. The receipt and drawer path no longer waits for an ERP print-authorization or receipt-rendering request.

## Prepare each till while ERP is available

1. Sign in, select the outlet and open the register. Run **Send & sync** so this browser has its cashier/register configuration, catalogue, prices and supported offline data. Confirm the app shell/assets are cached; use the existing storage-protection controls.
2. Install/start Esafe Printer Manager, trust its local certificate through its native settings and approve this exact website/browser. Assign and approve the exact receipt queue. Configure/test the printer and drawer on that workstation. Browser profiles and tills retain separate native identities/settings.
3. Enable silent printing and automatic receipts as required. Checkout receipts now use **Local receipt PDF**, generated from the on-device receipt designer for both online and offline selling. This replaces dependence on ERP PDF/raw receipt generation for checkout; legacy saved output values do not disable the local path.
4. Load the configured logo while online. It is retained in the local print-image cache. Test a real 58/80 mm receipt, cutter, Unicode and a single drawer pulse, then test with ERP unavailable. The native manager and physical printer must still be running/reachable locally.

First-time installation, fresh ERP authentication, PIN creation/reset/unlock and new printer-policy changes remain online operations. Existing lock controls are preserved. Offline operation uses the saved cashier session and last synchronized permissions; it cannot learn remote permission changes while ERP is unreachable.

## During an outage or exhausted compute allowance

The installed service worker serves the cached `/pos` shell without waiting for ERP. Cached startup falls back after 2.5 seconds of an unanswered bootstrap; device-identity resolution is bounded to 1.5 seconds. The first uncached visit still needs ERP.

Product browsing/scanning uses the cached catalogue. Quotes and sale submission have 2.5-second foreground deadlines. A timeout/network failure or 429 uses the existing durable offline queue for eligible transactions. A real validation/permission refusal remains an error. If an interrupted submission already committed on ERP, its unchanged sale idempotency key reconciles to that invoice instead of posting a second sale.

Queued sale and return receipt names now include their stable idempotency key, avoiding collisions between tills or two sales in the same second. Local receipts display cached taxes/charges and remain visibly marked queued/offline until posting. Price/stock differences or server refusals remain visible in the offline sales log and require review; a printed queued receipt is not proof of ERP posting.

### Native receipt and drawer flow

- The receipt snapshot is frozen locally before asynchronous preparation, so starting the next sale does not change or cancel its automatic native output.
- A PDF is built locally using the receipt designer, calibrated paper geometry, local fonts and cached/decoded images. No ERP receipt-output, PDF-rendering, payment-eligibility or print-intent registration call is required. A missing uncached image is omitted; a logo-only header falls back to the company name.
- The current cached cashier/outlet, saved receipt snapshot, reprint permission, exact native printer grant and workstation identity are checked locally. Test/setup printing, other document generation and new settings retain their server permission checks.
- A new eligible saved cash sale can open its configured drawer offline. Returns, on-account balances and historical reprints never trigger automatic pulses. Manual opening requires cached cash-out access, the open saved register and applicable owner/shared-register/workstation rules. Pin/timing values must match the saved exact receipt printer.
- The pulse remains a separate validated five-byte, single-copy intent. Native submitted/completed confirmation gates automatic receipt dispatch; a failed or uncertain pulse pauses automatic output. Explicit receipt continuation does not repeat the pulse.
- Original keys, exact payload journal, Web Locks and native idempotency prevent automatic replay after duplicate callbacks, tab changes or reload. Unknown acceptance still requires inspection. An explicit permitted reprint creates a new intent. Two disconnected physical tills cannot obtain a fresh global server decision; cross-device conflicts are reviewed when their evidence reconciles.

When silent printing is disabled, the explicit browser receipt route remains available. ERP-rendered invoices, reports and label preparation still need their source data/server services; installing a local printer bridge does not replicate ERPNext's entire database or administration features.

## Recovery and audit

Sales upload through the existing idempotent queue. Local print/drawer metadata remains in `esafepos-printing` while ERP is down and uploads through `esafepos.api.esafe_printing.sync_local_event` after recovery. A queued reference is resolved by its sale idempotency key; an unposted sale returns a deferred result. The endpoint checks the signed-in user/outlet/source, device identity when available, original/reprint identity and validated drawer metadata. It records **local workstation evidence; deferred audit**, rather than claiming advance server authorization or physical paper/drawer confirmation.

Audit import creates/updates print metadata only. It never posts an invoice, prints another receipt or opens a drawer. Existing pacing, deduplication, bounded retries and persistent acknowledgements remain in force to prevent the previous status-request storm. Changed permissions or conflicting original identities can refuse audit import; the local record remains for review.

Deploy app source and rebuilt assets together, then load the new build on all tills/duplicate tabs while ERP is available. No new DocType/field migration is needed beyond the existing print/drawer setup. Keep browser site data, unresolved print intents and the sale queue intact.

## Offline boundaries

Supported cached selling and the existing offline return/draft workflows remain available. Operations that require uncached/live facts still keep their existing guards: new login/register creation, account sales, gift-card or loyalty/store-credit balance redemption, ERP Pricing Rules without offline rules, serial/batch validation and live administrative/reporting functions. This change provides continued cached till operation and local receipt/drawer output; it does not invent offline balances, permissions or inventory facts.

## Verification

`offline-native-print-check.mjs` uses the actual vendored SDK, actual local PDF generation and IndexedDB journals with test-only native transport. It checks zero ERP printing API requests during disconnection, cached logo handling, automatic/manual pulses, reprints, reload deduplication, hanging ERP audit/render services, HTTP 429 compute exhaustion and durable checkout fallback. `local-print-policy-check.mjs`, printing/drawer orchestration, worker networking, receipt and checkout regressions cover the related boundaries. Physical printer output and live ERP reconciliation still require staging/workstation validation. New Python audit-import tests are included in `scripts/test_esafe_printing.py`; Python is unavailable in this workspace, so those tests must run in the deployment test environment.
