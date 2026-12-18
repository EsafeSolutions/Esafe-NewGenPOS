# Cloud compute usage and POS background requests

Frappe Cloud's Compute card is a daily web-request duration allowance, not a measurement of how busy the cashier's PC is. Slow API calls, page requests and reports add to it. Scheduled/background jobs are excluded from this particular allowance. The daily reset is at 00:00 UTC (05:30 in Sri Lanka); exhausting the allowance can return HTTP 429 and prevent new web requests. Source: [Frappe Cloud compute calculation](https://docs.frappe.io/cloud/billing/how-is-cpu-usage-compute-calculated-and-throttled).

The supplied December 18 screenshot shows 3.31088 of 4 hours consumed (about 83%), leaving approximately 41 minutes of request time. It shows a usage spike but does not identify which application or request caused it.

## Observed live request storm — December 18

Read-only inspection of Cloud Analytics for 15:45–16:45 site-local time identified `esafepos.api.esafe_printing.record_event` as the dominant series in both Frequent Requests and Slowest Requests. The chart bucket labelled 16:01 showed **3,753 requests** and **86.87 seconds** for that endpoint, versus 14 ping requests in the same count bucket. These are individual chart-bucket values, not hourly totals. The user reported three open tills/screens. Detailed Request Logs were unavailable on the current plan; no plan or site setting was changed.

Print status handling now coalesces identical in-flight events and superseded states, persists acknowledged signatures across reloads, and shares a report writer/last-send timestamp across tabs. Failed uploads wait at least 30 seconds before background retry; old users' records are deferred instead of sent under a different login. Background recovery queues at most ten records per pass and paces outgoing uploads to at most one per second per browser origin. Local print acceptance and drawer-first confirmation still proceed independently of these ERP audit uploads. Receipt-linked legacy drawer authorization retains its explicit audit confirmation/retry.

Deploy the source and rebuilt assets, then update all three tills and any duplicate POS tabs. An old tab can continue sending requests until it loads the fixed build. Preserve browser site data and queued sale/print evidence; do not erase the journal as a recovery shortcut. Compare the print-status series after all active tabs update. This addresses the observed excessive status traffic; it does not establish that every slow request or every outage has the same cause.

## Applied request reductions

| Automatic request | Before | After |
|---|---|---|
| Deferred live catalogue refresh | Revision request as often as every 300 ms | Wait for the normal 30-second interval; retain the pending refresh |
| Catalogue focus/visibility wake | Force a live item refresh | Respect the normal interval and refresh items only for a changed marker, fallback deadline or explicit change |
| Approval navigation badge | Every 10 seconds, including hidden tabs | Every 30 seconds while visible, unlocked and online; no overlapping reads |
| Report navigation access hints | Every 30 seconds plus focus events | Every five minutes; focus shares the same budget; a new user gets a fresh hint |
| Normal connection monitoring | Every 30 seconds plus visibility events | Every minute; visibility shares the same budget; explicit recheck and offline recovery remain available |

For a visible approver's tab, the last three scheduled monitors decrease from up to 600 requests/hour to 192 requests/hour, excluding startup, explicit actions and other services. This is a request-count estimate, not a measured percentage saving of cloud compute. Hidden/locked tabs skip navigation monitoring. A catalogue refresh that is busy no longer causes an additional rapid server loop.

Approval results can take up to 30 seconds to reach the navigation badge, and changed report-navigation permissions can take up to five minutes to appear. The approval panel has its own active refresh; server permission checks still apply to every protected operation. Local clocks, animations and native printer-manager WebSocket polling do not by themselves consume ERP API request time.

## Identify the actual expensive endpoints

Open the site's **Insights → Advanced analytics**, select the spike's date/time and inspect request counts and slowest requests. Rank methods by total duration (request count multiplied by average duration where a total is not shown), rather than looking only at the single slowest response. Record method/path, count, average duration, total duration and the number of open tills, dashboards and duplicate tabs. See [Frappe Cloud daily-limit investigation](https://docs.frappe.io/cloud/daily-usage-limit-reached).

Check these POS methods if they appear near the top: `catalog_sync.revision`, `catalog_sync.item_updates`, `catalog.get_full_catalog`, `reports.access`, `approval_requests.pending_requests`, dashboard methods, sale quotes and print/PDF rendering. Also inspect ERPNext reports and other integrations; the allowance is shared by the entire site.

Deploy source and rebuilt assets together, let active tills load the new build through the normal update flow, then compare a similar working period with similar sales/till counts. Close duplicate unused POS/report tabs. Keep the offline catalogue and unresolved sale/print queues intact. If business traffic still exhausts the allowance after addressing the expensive endpoints, choose a plan with enough daily compute. Changing an animation or upgrading the printer manager cannot restore an exhausted ERP web-request allowance.

## Verification

Passed: `node background-poll-check.mjs`, `node catalog-sync-check.mjs`, `node esafe-check.mjs`, `node drawer-check.mjs`, `node esafe-browser-check.mjs`, `node insights-access-browser-check.mjs`, `node connectivity-browser-check.mjs`, `npm run build` and `git diff --check`. Browser checks use localhost fixtures with mock ERP/native responses; they do not post live sales or print physical receipts. The real Cloud dashboard inspection was read-only. The fixes are prepared in this repository; deployed traffic reduction must be verified after every active till/tab updates.
