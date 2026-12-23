"""Read-only mobile dashboard. Every request rechecks document access."""
import frappe
from frappe import _
from frappe.utils import nowdate


def access():
    from esafepos.api import permissions, reports
    sales = reports.can_see_report("summary") and any(frappe.has_permission(dt, "read") for dt in ("POS Invoice", "Sales Invoice"))
    stock = permissions.allowed(permissions.ITEM_STOCK_VIEW) and frappe.has_permission("Item", "read") and frappe.has_permission("Warehouse", "read")
    buying = permissions.allowed(permissions.BUYING) and frappe.has_permission("Purchase Invoice", "read")
    return {"quick": bool(sales or stock), "selling": bool(sales), "buying": bool(buying),
            "stock": bool(stock), "accounting": bool(frappe.has_permission("GL Entry", "read")),
            "profit": bool(reports.can_see_profit())}


@frappe.whitelist()
def bootstrap():
    from esafepos import reports_access
    from esafepos.api import permissions, reports, session

    if frappe.session.user == "Guest":
        frappe.throw(_("Sign in to view the dashboard."), frappe.PermissionError)
    flags = access()
    if not any(flags[k] for k in ("quick", "selling", "buying", "stock", "accounting")):
        frappe.throw(_("Your account cannot view these dashboards."), frappe.PermissionError)
    viewing = set(reports_access.registers())
    assigned = session._user_profiles() or []
    viewing.update(p for p in assigned if permissions.can_use_outlet(p))
    allowed = permissions.allowed_companies()
    companies = frappe.get_list("Company", fields=["name"], order_by="name", limit_page_length=0)
    names = {c.name for c in companies if allowed is None or c.name in allowed}
    profiles = frappe.get_all(
        "POS Profile", filters={"name": ["in", sorted(viewing) or [""]], "disabled": 0},
        fields=["name", "company", "warehouse"], order_by="name asc",
    )
    profiles = [p for p in profiles if p.company in names]
    return {
        "today": nowdate(), "profiles": profiles,
        "companies": sorted(names), "access": flags,
    }


@frappe.whitelist()
def insights(section="quick", company=None, pos_profile=None, from_date=None, to_date=None,
             source="all", party="", warehouse="", search="", status="", date_type="cheque_date",
             due="", insight="", start=0, account="", price_list=""):
    from esafepos.api.dashboard_data import report
    config = bootstrap()
    if section not in ("quick", "buying", "selling", "stock", "accounting") or not config["access"].get(section):
        frappe.throw(_("You cannot view this dashboard section."), frappe.PermissionError)
    if pos_profile:
        profile = next((p for p in config["profiles"] if p.name == pos_profile), None)
        if not profile:
            frappe.throw(_("You cannot view this register."), frappe.PermissionError)
        if company and company != profile.company:
            frappe.throw(_("The register does not belong to this company."), frappe.PermissionError)
        company = profile.company
    if company not in config["companies"]:
        frappe.throw(_("Choose an accessible company."), frappe.PermissionError)
    return report(config, section, company, pos_profile, from_date, to_date, source, party,
                  warehouse, search, status, date_type, due, insight, start, account, price_list)


@frappe.whitelist()
def item_check(company=None, pos_profile=None, search="", warehouse="", price_list="", start=0):
    from esafepos.api.dashboard_items import lookup
    return lookup(bootstrap(), company, pos_profile, search, warehouse, price_list, start)
