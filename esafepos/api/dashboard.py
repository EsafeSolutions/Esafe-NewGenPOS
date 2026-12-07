"""Small, read-only bootstrap for the standalone mobile sales dashboard."""
import frappe
from frappe import _
from frappe.utils import nowdate


@frappe.whitelist()
def bootstrap():
    from esafepos import reports_access
    from esafepos.api import permissions, reports, session

    if not reports.can_see_report("summary"):
        frappe.throw(_("You're not allowed to see the sales reports."), frappe.PermissionError)
    viewing = set(reports_access.registers())
    assigned = session._user_profiles() or []
    viewing.update(p for p in assigned if permissions.can_use_outlet(p))
    allowed = permissions.allowed_companies()
    profiles = frappe.get_all(
        "POS Profile", filters={"name": ["in", sorted(viewing) or [""]], "disabled": 0},
        fields=["name", "company"], order_by="name asc",
    )
    profiles = [p for p in profiles if allowed is None or p.company in allowed]
    return {
        "today": nowdate(), "profiles": profiles,
        "companies": sorted({p.company for p in profiles if p.company}),
    }
