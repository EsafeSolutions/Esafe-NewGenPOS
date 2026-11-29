"""Manager-owned Insights choices for individual POS users.

An explicit choice replaces legacy POS report grants only. Company/outlet
scope, site feature switches and the external dashboard's permissions remain
authoritative. No ERPNext role or document permission is granted here.
"""
import hashlib
import json

import frappe

DOCTYPE = "EsafePOS User Report Access"
MODES = ("Use existing permissions", "Off", "Selected reports")
REPORTS = (
    ("summary", "Sales summary"), ("products", "Products"), ("profit", "Profit"),
    ("customers", "Customers"), ("outlets", "Outlets"), ("cashiers", "Cashiers"),
    ("dashboard", "Sales dashboard"), ("salespeople", "Salespeople"),
)
KEYS = tuple(key for key, label in REPORTS)


def policy(user=None, fresh=False):
    user = user or frappe.session.user
    if user == "Administrator" or not frappe.db.table_exists(DOCTYPE) or not frappe.db.exists(DOCTYPE, user):
        return {"mode": MODES[0], "reports": []}
    doc = frappe.get_doc(DOCTYPE, user) if fresh else frappe.get_cached_doc(DOCTYPE, user)
    mode = doc.get("access_mode")
    if mode not in MODES:
        return {"mode": "Off", "reports": []}
    return {"mode": mode, "reports": [key for key in KEYS if doc.get("report_" + key) in (1, "1")]}


def decision(report, user=None):
    """None means legacy rules; an explicit Off/selection also restricts managers."""
    if report not in KEYS:
        return False
    choice = policy(user)
    if choice["mode"] == MODES[0]:
        return None
    return choice["mode"] == "Selected reports" and report in choice["reports"]


def revision(choice):
    return hashlib.sha256(json.dumps([choice["mode"], sorted(choice["reports"])]).encode("utf-8")).hexdigest()


def require_manager():
    from esafepos import user_access

    if not user_access.native_manager() or not frappe.has_permission("EsafePOS Settings", "write"):
        frappe.throw(frappe._("Only an ERPNext System Manager or EsafePOS Manager with Settings write access may manage Insights access."), frappe.PermissionError)


def validate_policy(doc):
    require_manager()
    from esafepos.api.user_access import _check_user

    _check_user(doc.user, require_enabled=False)
    before = doc.get_doc_before_save()
    if before and before.user != doc.user:
        frappe.throw(frappe._("The user on an Insights access record cannot be changed."))
    if doc.access_mode not in MODES:
        frappe.throw(frappe._("Choose a valid Insights access option."))
    for key in KEYS:
        if doc.get("report_" + key) not in (None, "", 0, 1, "0", "1"):
            frappe.throw(frappe._("Choose allowed or denied for each report."))
        if doc.access_mode != "Selected reports":
            doc.set("report_" + key, 0)


def has_permission(doc, ptype=None, user=None, **kwargs):
    """Protect native ERP form reads/writes as well as the POS editor."""
    from esafepos import user_access
    from esafepos.api.permissions import allowed_companies

    user = user or frappe.session.user
    if not user_access.native_manager(user) or not frappe.has_permission("EsafePOS Settings", "write", user=user):
        return False
    if not doc or not doc.get("user"):
        return True
    if doc.user in ("Administrator", "Guest"):
        return False
    scope, theirs = allowed_companies(user), allowed_companies(doc.user)
    return scope is None or (theirs is not None and theirs <= scope)


def query_conditions(user=None):
    from esafepos import user_access
    from esafepos.api.permissions import allowed_companies

    user = user or frappe.session.user
    if not user_access.native_manager(user) or not frappe.has_permission("EsafePOS Settings", "write", user=user):
        return "1=0"
    scope = allowed_companies(user)
    if scope is None:
        return ""
    companies = ",".join(frappe.db.escape(company) for company in sorted(scope)) or "NULL"
    return """`tabEsafePOS User Report Access`.user in (
        select `user` from `tabUser Permission` where `allow`='Company'
        group by `user` having count(*) > 0
        and sum(case when `for_value` not in ({0}) then 1 else 0 end)=0
    )""".format(companies)
