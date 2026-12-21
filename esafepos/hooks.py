# Copyright (c) 2026 Esafe (PVT) LTD
# SPDX-License-Identifier: AGPL-3.0-only
# "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
app_name = "esafepos"
app_title = "ESAFE POS"
app_publisher = "Esafe (PVT) LTD"
app_description = "ESAFE POS: professional, multi-business Point of Sale for ERPNext / Frappe"
app_email = "hello@esafe.lk"
app_license = "AGPL-3.0-only"

required_apps = ["erpnext"]

# Frappe's apps screen (/apps, Frappe 15 and 16) and the Frappe 16 desk list an
# app only when it declares itself here. Shown to whoever may open the till.
# The Frappe 16 desk tile and sidebar are the files in desktop_icon/ and
# workspace_sidebar/, which Frappe 16 imports on every migrate.
add_to_apps_screen = [
    {
        "name": app_name,
        "logo": "/assets/esafepos/pos/pos-icon.svg",
        "title": app_title,
        "route": "/pos",
        "has_permission": "esafepos.api.session.can_open_till",
    }
]

after_install = "esafepos.install.after_install"

# The EsafePOS Stock app (0.68.0): before a stock count is submitted in the desk,
# what moved after it was counted and what open shifts still hold.
doctype_js = {"Stock Reconciliation": "public/js/stock_reconciliation.js"}
# Runs on every app update (Frappe Cloud deploy), keeps the EsafePOS roles and
# custom fields in place on existing sites without shell access.
after_migrate = "esafepos.install.ensure_setup"

# Self-healer: re-drive any register shift stuck in "Closing" (a consolidation
# that timed out or failed) toward "Closed", serialized so it never collides
# with a live close. This is the backstop that guarantees no shift is ever left
# half-closed for the next cashier to stumble into.
scheduler_events = {
    "cron": {
        "*/10 * * * *": [
            "esafepos.api.register.reconcile_stuck_closings",
        ],
        # Forgotten-shift alert. Hourly is enough, it emails once per shift
        # (de-duped by the session's overdue_notified flag) and never closes a
        # till, so it can't race anything.
        "0 * * * *": [
            "esafepos.api.register.notify_overdue_sessions",
        ],
        # Cashback, once a day and in this order: write off what expired, then
        # book the days that have ended to the accounts (one summary Journal
        # Entry per company, day and outlet cost center). One job so the two
        # steps can never run out of order.
        "30 0 * * *": [
            "esafepos.cashback.nightly",
        ],
        # Customer balances spent across companies of a group: yesterday's
        # lines booked as Inter Company Journal Entry pairs (one per day, pair
        # of companies and kind of balance).
        "45 0 * * *": [
            "esafepos.inter_company.nightly",
        ],
        # Other currencies set to Automatic: the day's published rate, less the
        # shop's margin, saved as ERPNext Currency Exchange.
        "15 0 * * *": [
            "esafepos.currency.daily_rates",
        ],
    },
}

# Demo builder only (esafepos/demo_data.py). Dates the documents of a demo
# history through Frappe's own hook instead of patching the framework at
# runtime. It returns at once unless a demo run has set
# frappe.flags.esafepos_demo_stamp, so a real sale is never touched.
has_permission = {
    "EsafePOS User Report Access": "esafepos.report_permissions.has_permission",
    "EsafePOS HR Payroll Batch": "esafepos.hr_setup.has_permission",
    "EsafePOS B2B Settlement": "esafepos.b2b_setup.has_permission",
    "EsafePOS Customer Cheque": "esafepos.b2b_setup.has_permission",
}
permission_query_conditions = {
    "EsafePOS User Report Access": "esafepos.report_permissions.query_conditions",
    "EsafePOS HR Payroll Batch": "esafepos.hr_setup.query_conditions",
    "EsafePOS B2B Settlement": "esafepos.b2b_setup.query_conditions",
    "EsafePOS Customer Cheque": "esafepos.b2b_setup.query_conditions",
}

doc_events = {
    "Delivery Note": {"before_submit": ["esafepos.api.expiry.validate_sale_expiry", "esafepos.api.warranties.snapshot_sale"], "on_submit": "esafepos.api.warranties.sync_serial_warranty"},
    "Item": {"on_update": "esafepos.api.catalog_sync.changed", "on_trash": "esafepos.api.catalog_sync.changed"},
    "Item Price": {"on_update": "esafepos.api.catalog_sync.changed", "on_trash": "esafepos.api.catalog_sync.changed"},
    "POS Price Book": {"on_update": "esafepos.api.catalog_sync.changed", "on_trash": "esafepos.api.catalog_sync.changed"},
    "Stock Ledger Entry": {"after_insert": "esafepos.api.catalog_sync.changed", "on_change": "esafepos.api.catalog_sync.changed"},
    "Bin": {"on_change": "esafepos.api.catalog_sync.changed"},
    "POS Invoice": {
        "before_insert": "esafepos.demo_data.apply_demo_stamp",
        # ERPNext 16 leaves loyalty points owing on a POS Invoice (see there).
        "before_submit": ["esafepos.erpnext_compat.settle_points_outstanding", "esafepos.api.expiry.validate_sale_expiry", "esafepos.api.warranties.snapshot_sale"],
        "before_cancel": "esafepos.loyalty_change.cancel_invoice",
        "on_submit": "esafepos.api.catalog_sync.changed",
        "on_cancel": "esafepos.api.catalog_sync.changed",
    },
    "Sales Invoice": {
        "before_validate": "esafepos.api.b2b_returns.prepare_return_loyalty",
        "before_submit": ["esafepos.api.b2b_returns.validate_return", "esafepos.api.expiry.validate_sale_expiry"],
        "on_submit": ["esafepos.api.catalog_sync.changed", "esafepos.api.b2b_returns.consume_approval", "esafepos.api.warranties.sync_serial_warranty"],
        "on_cancel": "esafepos.api.catalog_sync.changed",
        "before_cancel": "esafepos.loyalty_change.cancel_invoice",
        "before_insert": [
            "esafepos.demo_data.apply_demo_stamp",
            # The close's merged invoice keeps no "paid in" figures (esafepos.paid_in).
            "esafepos.paid_in.clear_on_merged",
        ],
    },
    "Purchase Receipt": {"on_submit": "esafepos.api.warranties.capture_supplier_warranty"},
    "Purchase Invoice": {"on_submit": "esafepos.api.warranties.capture_supplier_warranty"},
    "Stock Entry": {"before_insert": "esafepos.demo_data.apply_demo_stamp",
                    "on_submit": "esafepos.api.catalog_sync.changed", "on_cancel": "esafepos.api.catalog_sync.changed"},
    # A deleted merged count gives its shared count back (esafepos.api.stock_app).
    "Stock Reconciliation": {"on_trash": "esafepos.api.stock_app.on_reconciliation_trash",
                             "on_submit": "esafepos.api.catalog_sync.changed", "on_cancel": "esafepos.api.catalog_sync.changed"},
    "POS Opening Entry": {"before_insert": "esafepos.demo_data.apply_demo_stamp"},
    "POS Closing Entry": {"before_insert": "esafepos.demo_data.apply_demo_stamp"},
    "Payment Entry": {"before_insert": "esafepos.demo_data.apply_demo_stamp",
                      "before_cancel": "esafepos.api.b2b_payments.guard_collection_cancel",
                      "on_cancel": "esafepos.api.b2b_payments.payment_cancelled"},
    "Journal Entry": {"before_cancel": "esafepos.loyalty_change.guard_funding_cancel"},
}

# The till's service worker has to come from the site ROOT to be allowed to
# control /pos, and Frappe never serves a .js file from an app's www folder.
# This renderer answers /sw.js and nothing else (see esafepos/service_worker.py).
# v13 has no page_renderer hook, so the till there stays online-only.
page_renderer = ["esafepos.service_worker.ServiceWorkerPage"]

# The POS single-page app is served at /pos (see esafepos/www/pos.py).
# All sub-paths resolve to the same page; the frontend uses a hash router.
website_route_rules = [
    {"from_route": "/inventory-dashboard", "to_route": "inventory_dashboard"},
    {"from_route": "/b2b-invoice", "to_route": "b2b_invoice"},
    {"from_route": "/pos/<path:app_path>", "to_route": "pos"},
]
