"""Company-scoped warehouse management for the standalone inventory app."""
import frappe
from frappe import _
from frappe.utils import cint, flt

from esafepos.api.inventory_dashboard import _scope
from esafepos.api import permissions


def _editable():
    return bool(permissions.is_manager() and frappe.has_permission("Warehouse", "write"))


@frappe.whitelist()
def list_warehouses(pos_profile):
    profile, unused = _scope(pos_profile)
    rows = frappe.get_list("Warehouse", filters={"company": profile.company},
                           fields=["name", "warehouse_name", "parent_warehouse", "is_group", "disabled", "modified"],
                           order_by="lft asc", limit_page_length=1001)
    if len(rows) > 1000:
        frappe.throw(_("Use ERPNext to manage companies with more than 1000 warehouses."))
    return {"company": profile.company, "rows": rows, "can_manage": _editable()}


def _warehouse(pos_profile, warehouse):
    profile, unused = _scope(pos_profile)
    doc = frappe.get_doc("Warehouse", warehouse)
    doc.check_permission("read")
    if doc.company != profile.company:
        frappe.throw(_("Choose a warehouse in this outlet's company."), frappe.PermissionError)
    return profile, doc


@frappe.whitelist()
def warehouse_items(pos_profile, warehouse, start=0):
    profile, doc = _warehouse(pos_profile, warehouse)
    if doc.is_group:
        frappe.throw(_("Choose a stock warehouse, not a group."))
    try:
        offset = int(start)
    except (TypeError, ValueError):
        frappe.throw(_("Invalid item page."))
    if offset < 0 or offset > 50000:
        frappe.throw(_("Invalid item page."))
    # Bin permission queries can hide rows. Item details are fetched separately
    # through native Item permissions before any description/image is returned.
    bins = frappe.get_list("Bin", filters={"warehouse": warehouse},
                           fields=["item_code", "actual_qty", "reserved_qty", "valuation_rate", "stock_value"],
                           order_by="item_code asc", limit_start=offset, limit_page_length=51)
    codes = [row.item_code for row in bins[:50]]
    filters = {"name": ["in", codes]}
    items = frappe.get_list("Item", filters=filters,
                            fields=["name", "item_name", "stock_uom", "image"], limit_page_length=50) if codes else []
    by_code = {item.name: item for item in items}
    rows = []
    for row in bins[:50]:
        item = by_code.get(row.item_code)
        if item:
            rows.append({"item_code": item.name, "item_name": item.item_name, "image": item.image,
                         "uom": item.stock_uom, "actual_qty": row.actual_qty, "reserved_qty": row.reserved_qty,
                         "cost_rate": row.valuation_rate, "stock_value": row.stock_value})
    return {"rows": rows, "has_more": len(bins) > 50, "next_start": offset + 50,
            "currency": frappe.get_cached_value("Company", profile.company, "default_currency")}


@frappe.whitelist(methods=["POST"])
def set_disabled(pos_profile, warehouse, disabled, expected_modified):
    profile, doc = _warehouse(pos_profile, warehouse)
    if not _editable():
        frappe.throw(_("Warehouse manager and native write access are required."), frappe.PermissionError)
    doc.check_permission("write")
    if str(disabled) not in ("0", "1"):
        frappe.throw(_("Choose enabled or disabled."))
    if not expected_modified or str(doc.modified) != str(expected_modified):
        frappe.throw(_("Warehouse changed. Refresh and review it again."))
    target = cint(disabled)
    if doc.is_group:
        frappe.throw(_("Manage warehouse groups in ERPNext."))
    if target and not doc.disabled:
        if frappe.db.exists("POS Profile", {"warehouse": warehouse, "disabled": 0}):
            frappe.throw(_("This warehouse is used by an enabled POS outlet. Reassign the outlet in ERPNext first."))
        # These checks intentionally include records hidden by row permissions:
        # disabling a warehouse must not strand stock or outstanding orders.
        for field in ("actual_qty", "reserved_qty", "ordered_qty", "indented_qty", "planned_qty"):
            if frappe.db.exists("Bin", {"warehouse": warehouse, field: ["!=", 0]}):
                frappe.throw(_("Move stock and resolve reservations and outstanding orders before disabling this warehouse."))
        from esafepos.api.catalog import pos_reserved_map
        if any(abs(flt(qty)) > 0.000001 for qty in pos_reserved_map(warehouse).values()):
            frappe.throw(_("Close open POS sales before disabling this warehouse."))
    doc.disabled = target
    doc.save()  # Native Warehouse validations, optimistic timestamp and hooks.
    return {"name": doc.name, "disabled": cint(doc.disabled), "modified": str(doc.modified)}
