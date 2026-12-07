# Mobile dashboard

Open `/dashboard` on the same HTTPS website as the POS, or choose **Open mobile dashboard** in POS Insights. Sign in with the existing ERPNext account. The dashboard is a separate app from the till and does not open a register.

Choose a company or register, then Today, 7 days or Month. Dates use the site's day. Figures use the company currency and the existing sales summary report: total sales includes tax and returns, returns retain their negative sign, and item quantity is net of returns. Payment amounts are after change. **Refresh dashboard** fetches current permissions, the site date and the report again.

Tap **Install dashboard** in a supported browser. Android/Chrome can show its install prompt; on iPhone, open the page in Safari and choose **Share → Add to Home Screen → Add**. The installed dashboard opens independently from ESAFE POS. Browser installation support varies; HTTPS is required on a deployed site. Frappe 13 lacks the root service-worker renderer hook, so worker-dependent installation is not guaranteed there.

Existing sales-summary permissions, assigned registers, report-viewer scope and company restrictions apply. A manager can grant access using the existing report settings; this feature adds no roles or DocTypes. Reports require a connection. No dashboard responses or authenticated HTML are saved in service-worker caches or browser storage.

## Build and verify

`cd frontend` then `npm run build` builds the till and the separate dashboard entry into the committed `esafepos/public/pos/` assets. Deploy the updated Frappe app normally; this source change does not deploy a live site.

Run `python -m unittest esafepos.api.test_dashboard` for bootstrap permission/scope checks. `cd frontend` then `node dashboard-preview.mjs` starts a local server on a printed available port using explicitly synthetic QA data. `/dashboard?empty`, `?denied` and `?expired` exercise empty, restricted and expired-session states. This fixture is not served by the production app. Browser screenshots are in `docs/screenshots/dashboard/`.
