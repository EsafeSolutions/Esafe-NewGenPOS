"""Read-only shift posting diagnostics for repair through native ERPNext forms."""
from datetime import timedelta
import math

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, now_datetime

from esafepos.api import permissions
from esafepos.api.closing_repairs import _scope, _company


def _finding(row, code, severity, message, action, doctype="Item", name=None):
    row["findings"].append({"code": code, "severity": severity, "message": _(message),
        "action": _(action), "doctype": doctype, "name": name or row["item_code"]})


def _read_doc(doctype, name, cache):
    key = (doctype, name)
    if key not in cache:
        if not name or not frappe.db.exists(doctype, name):
            cache[key] = None
        else:
            doc = frappe.get_doc(doctype, name)
            doc.check_permission("read")
            cache[key] = doc
    return cache[key]


def _inspect_line(line, invoice, company, validate_price, can_stock, cache, balances):
    from erpnext.stock.utils import get_stock_balance

    row = {"invoice": invoice.name, "item_code": line.item_code or "", "item_name": line.get("item_name") or "",
        "warehouse": line.warehouse or "", "posting_date": str(invoice.posting_date),
        "posting_time": str(invoice.posting_time or "00:00:00"), "source": line.get("source") or "POS Invoice Item",
        "selling_rate": None, "stock_qty": None, "historical_qty": None, "historical_rate": None,
        "item_valuation_rate": None, "effective_rate": None, "stock_uom": "", "findings": []}
    factor = flt(line.get("conversion_factor")) or 1
    row["stock_qty"] = flt(line.get("qty")) * factor
    if row["source"] == "POS Invoice Item":
        row["selling_rate"] = flt(line.get("base_net_rate")) / factor
    try:
        item = _read_doc("Item", row["item_code"], cache)
    except frappe.PermissionError:
        _finding(row, "item_unreadable", "unchecked", "Item checks could not be completed: read access is required.",
                 "Ask an authorized ERPNext user to review this item.")
        return row
    if item is None:
        _finding(row, "missing_item", "blocker", "Item record is missing.", "Restore or correct the referenced item in ERPNext.")
        return row
    row["item_name"] = item.item_name
    row["stock_uom"] = item.stock_uom
    row["item_valuation_rate"] = flt(item.get("valuation_rate"))
    if cint(item.disabled):
        _finding(row, "disabled_item", "blocker", "Item is disabled.", "Open Item, clear Disabled, and save if this product should be enabled.")
    if cint(item.has_variants):
        _finding(row, "item_template", "blocker", "An item template was used instead of a variant.", "Review the original invoice and correct it through ERPNext's amendment workflow.")
    if item.get("end_of_life") and str(item.end_of_life)[:10] < str(invoice.posting_date)[:10]:
        _finding(row, "expired_item", "blocker", "Item end-of-life precedes this invoice.", "Review the Item end-of-life date and the original invoice.")
    if row["selling_rate"] is not None and row["selling_rate"] <= 0 and not cint(invoice.is_return):
        _finding(row, "nonpositive_price", "review", "The recorded net selling price is zero or negative.", "Review the sale, discounts and free-item treatment before choosing a valuation.")
    if not cint(item.is_stock_item):
        return row
    try:
        warehouse = _read_doc("Warehouse", row["warehouse"], cache)
    except frappe.PermissionError:
        _finding(row, "warehouse_unreadable", "unchecked", "Warehouse checks could not be completed: read access is required.",
                 "Ask an authorized stock user to review this warehouse.", "Warehouse", row["warehouse"])
        return row
    if warehouse is None or warehouse.company != company or cint(warehouse.disabled) or cint(warehouse.is_group):
        _finding(row, "invalid_warehouse", "blocker", "Stock warehouse is missing, disabled, a group, or belongs to another company.",
                 "Review the invoice warehouse and Warehouse setup in ERPNext.", "Warehouse", row["warehouse"])
        return row
    if not can_stock:
        _finding(row, "stock_access", "unchecked", "Historical stock and valuation were not checked.",
                 "Run this report with View warehouse stock access.", "Warehouse", row["warehouse"])
        return row
    when = get_datetime("{} {}".format(invoice.posting_date, invoice.posting_time or "00:00:00")) - timedelta(seconds=1)
    key = (row["item_code"], row["warehouse"], str(when))
    try:
        if key not in balances:
            balances[key] = get_stock_balance(row["item_code"], row["warehouse"], str(when.date()), str(when.time()), with_valuation_rate=True)
        qty, rate = balances[key]
        qty, rate = flt(qty), flt(rate)
        if not math.isfinite(qty) or not math.isfinite(rate):
            raise ValueError("Non-finite stock balance")
    except Exception:
        # A failed read must not hide the rest of a shift or claim a clean scan.
        _finding(row, "stock_check_failed", "unchecked", "Historical stock lookup failed.",
                 "Review Stock Ledger for this item, warehouse and posting date.", "Stock Ledger", row["item_code"])
        return row
    row["historical_qty"], row["historical_rate"] = qty, rate
    effective = rate if rate > 0 else row["item_valuation_rate"]
    row["effective_rate"] = effective
    if effective <= 0 and not cint(line.get("allow_zero_valuation_rate")):
        _finding(row, "missing_valuation", "review", "Historical valuation and Item fallback valuation are both missing or zero.",
                 "Review incoming Purchase Receipts or Stock Entries in Stock Ledger. Enter a verified Item valuation if appropriate; use Stock Reconciliation only for a justified correction. ERPNext may use other incoming rates during posting.")
    if qty <= 0 or (not cint(invoice.is_return) and qty < row["stock_qty"]):
        _finding(row, "stock_shortage", "review", "Historical stock is nonpositive or below this invoice's quantity.",
                 "Review Stock Ledger and missing incoming stock. Quantities shown exclude this shift's unposted movements; resolve the stock history in ERPNext.", "Stock Ledger", row["item_code"])
    if validate_price and not cint(invoice.is_return) and row["selling_rate"] is not None:
        if effective > row["selling_rate"]:
            _finding(row, "below_valuation", "review", "Recorded net selling price is below the available valuation rate.",
                     "Review the sale and its cost. If below-cost selling is approved, review Selling Settings; changing Item Price does not change this recorded sale.")
        if flt(item.get("last_purchase_rate")) > row["selling_rate"]:
            _finding(row, "below_purchase", "review", "Recorded net selling price is below the Item's current last purchase rate.",
                     "Review purchase records and Selling Settings. This current purchase rate may differ from the rate used during consolidation.")
    if cint(item.has_serial_no) or cint(item.has_batch_no):
        _finding(row, "tracked_stock", "review", "Serial or batch allocation needs native ERPNext review.",
                 "Review serial/batch allocations on the original POS Invoice and incoming stock.", "POS Invoice", invoice.name)
    return row


@frappe.whitelist()
def get_report(session):
    shift = _scope(session)
    company = _company(shift)
    # get_list applies invoice permissions; never export inaccessible invoices.
    invoices = frappe.get_list("POS Invoice", filters={"esafepos_session": shift.name, "docstatus": 1,
        "consolidated_invoice": ["is", "not set"]},
        fields=["name", "posting_date", "posting_time", "is_return"], order_by="posting_date, posting_time, name", limit_page_length=0)
    headers = {invoice.name: invoice for invoice in invoices}
    cache, balances, rows, notes = {}, {}, [], []
    validate_price = None
    try:
        settings = frappe.get_doc("Selling Settings")
        settings.check_permission("read")
        validate_price = bool(cint(settings.validate_selling_price))
    except frappe.PermissionError:
        notes.append(_("Selling Settings could not be read; below-cost policy checks were not completed."))
    can_stock = permissions.allowed(permissions.ITEM_STOCK_VIEW)
    if headers:
        for doctype in ("POS Invoice Item", "Packed Item"):
            fields = ["parent", "item_code", "item_name", "warehouse", "qty"]
            if doctype == "POS Invoice Item":
                fields += ["base_net_rate", "conversion_factor", "allow_zero_valuation_rate"]
            lines = frappe.get_all(doctype, filters={"parent": ["in", list(headers)], "parenttype": "POS Invoice"},
                                   fields=fields, order_by="parent, idx", limit_page_length=0)
            for line in lines:
                line["source"] = doctype
                row = _inspect_line(line, headers[line.parent], company, validate_price, can_stock, cache, balances)
                if row["findings"]:
                    rows.append(row)
    errors = []
    for error in [shift.get("closing_error")] + [day.closing_error for day in shift.get("erpnext_days") or [] if day.closing_status == "Failed"]:
        if error and error not in errors:
            errors.append(error)
    return {"session": shift.name, "pos_profile": shift.pos_profile, "company": company,
        "currency": frappe.get_cached_value("Company", company, "default_currency"), "generated_at": str(now_datetime()),
        "invoice_count": len(invoices), "rows": rows, "saved_errors": errors, "notes": notes,
        "selling_price_validation": validate_price,
        "limitations": _("Read-only preflight for invoices you can read. Historical stock is checked before each invoice; unposted shift movements, consolidation, accounting/tax rules, serial/batch validation and custom ERPNext validations are not simulated. Review findings are potential causes, not proven posting failures. Retry closing after repairs to obtain ERPNext's final validation.")}
