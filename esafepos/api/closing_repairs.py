"""Manager repairs for failed POS posting, using native settings and stock entries."""
from datetime import timedelta
import math

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, now_datetime

from esafepos.api import permissions, audit


def _manager():
    if not permissions.is_manager():
        frappe.throw(_("A manager must resolve closing issues."), frappe.PermissionError)


@frappe.whitelist()
def selling_price_policy():
    _manager()
    doc = frappe.get_doc("Selling Settings")
    doc.check_permission("read")
    return {"enabled": cint(doc.validate_selling_price),
            "can_write": bool(frappe.has_permission("Selling Settings", "write"))}


@frappe.whitelist(methods=["POST"])
def set_selling_price_policy(enabled, expected):
    _manager()
    if str(enabled) not in ("0", "1") or str(expected) not in ("0", "1"):
        frappe.throw(_("Choose on or off."))
    doc = frappe.get_doc("Selling Settings")
    doc.check_permission("read")
    doc.check_permission("write")
    # The singleton has no normal parent row to lock.
    fields = frappe.db.sql("select field, value from tabSingles where doctype=%s for update", ("Selling Settings",))
    doc.reload()
    if cint(dict(fields).get("validate_selling_price")) != int(expected):
        frappe.throw(_("This setting changed. Refresh and review it before saving."))
    doc.validate_selling_price = int(enabled)
    doc.save()
    frappe.clear_cache(doctype="Selling Settings")
    audit.log("Selling price validation changed", detail="{} → {} (all companies and outlets)".format(expected, enabled),
              reference_doctype="Selling Settings", reference_name="Selling Settings")
    return {"enabled": cint(doc.validate_selling_price), "can_write": True}


@frappe.whitelist()
def price_update_policy():
    _manager()
    doc = frappe.get_doc("Stock Settings")
    doc.check_permission("read")
    return {"enabled": cint(doc.get("update_existing_price_list_rate")),
            "auto_insert_enabled": cint(doc.get("auto_insert_price_list_rate_if_missing")),
            "can_write": bool(frappe.has_permission("Stock Settings", "write"))}


@frappe.whitelist(methods=["POST"])
def set_price_update_policy(enabled, expected):
    """Control ERPNext's automatic overwriting of standing Item Price rates."""
    _manager()
    if str(enabled) not in ("0", "1") or str(expected) not in ("0", "1"):
        frappe.throw(_("Choose on or off."))
    doc = frappe.get_doc("Stock Settings")
    doc.check_permission("read")
    doc.check_permission("write")
    fields = frappe.db.sql("select field, value from tabSingles where doctype=%s for update", ("Stock Settings",))
    doc.reload()
    if cint(dict(fields).get("update_existing_price_list_rate")) != int(expected):
        frappe.throw(_("This setting changed. Refresh and review it before saving."))
    doc.update_existing_price_list_rate = int(enabled)
    doc.save()
    frappe.clear_cache(doctype="Stock Settings")
    audit.log("Automatic item price updates changed", detail="{} → {} (all companies and outlets)".format(expected, enabled),
              reference_doctype="Stock Settings", reference_name="Stock Settings")
    return {"enabled": cint(doc.update_existing_price_list_rate),
            "auto_insert_enabled": cint(doc.get("auto_insert_price_list_rate_if_missing")), "can_write": True}


def _scope(session):
    _manager()
    doc = frappe.get_doc("POS Register Session", session)
    doc.check_permission("read")
    permissions.assert_outlet(doc.pos_profile)
    failed_days = [row for row in doc.get("erpnext_days") or [] if row.closing_status == "Failed"]
    if not (doc.status == "Closing" and doc.closing_status == "Failed") and not (doc.status == "Open" and failed_days):
        frappe.throw(_("Refresh the register. This shift no longer has a failed closing."))
    return doc


@frappe.whitelist()
def closing_issues(session):
    """Return current disabled products separately from saved posting failures."""
    doc = _scope(session)
    invoices = frappe.get_list("POS Invoice", filters={"esafepos_session": doc.name,
        "docstatus": 1, "consolidated_invoice": ["is", "not set"]},
        fields=["name"], limit_page_length=0)
    names = [row.name for row in invoices]
    codes = set()
    if names:
        for doctype in ("POS Invoice Item", "Packed Item"):
            rows = frappe.get_all(doctype, filters={"parent": ["in", names], "parenttype": "POS Invoice"},
                fields=["item_code"], limit_page_length=0)
            codes.update(row.item_code for row in rows if row.item_code)
    issues = []
    for code in sorted(codes):
        item = frappe.get_doc("Item", code)
        item.check_permission("read")
        if cint(item.disabled):
            issues.append({"item_code": code, "message": _("Item {0} is disabled").format(code),
                "can_enable": bool(frappe.has_permission("Item", "write", doc=item))})
    errors = [doc.get("closing_error")]
    errors.extend(row.closing_error for row in doc.get("erpnext_days") or [] if row.closing_status == "Failed")
    saved_errors = []
    for error in errors:
        if error and error not in saved_errors:
            saved_errors.append(error)
    # Stored posting failures are history, not a fresh item-state check.
    # Keep them for diagnosis without presenting a repaired item as disabled.
    return {"issues": issues, "saved_errors": saved_errors}


@frappe.whitelist(methods=["POST"])
def enable_closing_item(session, item_code):
    context = closing_issues(session)
    if not any(row.get("item_code") == item_code for row in context["issues"]):
        frappe.throw(_("Choose a disabled item from this shift's unposted sales."))
    item = frappe.get_doc("Item", item_code, for_update=True)
    item.check_permission("read")
    item.check_permission("write")
    if cint(item.disabled):
        item.disabled = 0
        item.save()
        audit.log("Closing item enabled", reference_doctype="Item", reference_name=item_code,
                  detail="Enabled for failed shift " + session)
    return closing_issues(session)


@frappe.whitelist(methods=["POST"])
def enable_all_closing_items(session):
    context = closing_issues(session)
    items = []
    # Check every permission before changing any product. The request is atomic.
    for row in context["issues"]:
        if row.get("item_code"):
            item = frappe.get_doc("Item", row["item_code"], for_update=True)
            item.check_permission("read")
            item.check_permission("write")
            items.append(item)
    for item in items:
        if cint(item.disabled):
            item.disabled = 0
            item.save()
            audit.log("Closing item enabled", reference_doctype="Item", reference_name=item.name,
                      detail="Bulk enabled for failed shift " + session)
    return closing_issues(session)


def _company(session):
    return frappe.get_cached_value("POS Profile", session.pos_profile, "company")


def _candidates(session):
    invoices = frappe.get_list("POS Invoice", filters={"esafepos_session": session.name, "docstatus": 1,
        "is_return": 0, "consolidated_invoice": ["is", "not set"]},
        fields=["name", "posting_date", "posting_time"], limit_page_length=0)
    found = {}
    dates = {row.name: get_datetime("{} {}".format(row.posting_date, row.posting_time or "00:00:00")) for row in invoices}
    rows = frappe.get_all("POS Invoice Item", filters={"parent": ["in", list(dates)]},
        fields=["parent", "item_code", "item_name", "warehouse", "base_net_rate", "conversion_factor"],
        limit_page_length=0) if dates else []
    for row in rows:
        if not row.warehouse:
            continue
        posted = dates[row.parent]
        key = (row.item_code, row.warehouse)
        rate = flt(row.base_net_rate) / (flt(row.conversion_factor) or 1)
        if key not in found:
            found[key] = {"item_code": row.item_code, "item_name": row.item_name, "warehouse": row.warehouse,
                "first_sale": str(posted), "selling_rate": rate}
        else:
            found[key]["first_sale"] = min(found[key]["first_sale"], str(posted))
            found[key]["selling_rate"] = min(found[key]["selling_rate"], rate)
    return list(found.values())


@frappe.whitelist()
def repair_context(session):
    doc = _scope(session)
    can_create = permissions.allowed(permissions.ITEM_STOCK_ADJUST) and frappe.has_permission("Stock Reconciliation", "create")
    return {"items": _candidates(doc), "can_create": bool(can_create),
            "can_submit": bool(can_create and frappe.has_permission("Stock Reconciliation", "submit")),
            "status": doc.status, "currency": frappe.get_cached_value("Company", _company(doc), "default_currency")}


def _target(session, item_code, warehouse, posting_date=None, posting_time=None):
    doc = _scope(session)
    if not permissions.allowed(permissions.ITEM_STOCK_ADJUST):
        frappe.throw(_("You are not allowed to adjust stock."), frappe.PermissionError)
    match = next((r for r in _candidates(doc) if r["item_code"] == item_code and r["warehouse"] == warehouse), None)
    if not match:
        frappe.throw(_("Choose an item and warehouse from this shift's unposted sales."))
    item = frappe.get_doc("Item", item_code)
    item.check_permission("read")
    if not item.is_stock_item or item.has_serial_no or item.has_batch_no or item.has_variants or item.disabled:
        frappe.throw(_("Use ERPNext for disabled, serial, batch, variant or non-stock items."))
    store = frappe.get_doc("Warehouse", warehouse)
    store.check_permission("read")
    if store.company != _company(doc) or store.is_group or store.disabled:
        frappe.throw(_("Choose an enabled warehouse in this shift's company."), frappe.PermissionError)
    if bool(posting_date) != bool(posting_time):
        frappe.throw(_("Provide both the posting date and time."))
    when = get_datetime("{} {}".format(posting_date, posting_time)) if posting_date and posting_time else get_datetime(match["first_sale"]) - timedelta(seconds=1)
    if when >= get_datetime(match["first_sale"]) or when > now_datetime():
        frappe.throw(_("The valuation correction must be dated before the first affected sale."))
    from erpnext.stock.utils import get_stock_balance

    qty, rate = get_stock_balance(item_code, warehouse, str(when.date()), str(when.time()), with_valuation_rate=True)
    return doc, {"item_code": item_code, "warehouse": warehouse, "qty": flt(qty), "valuation_rate": flt(rate),
        "posting_date": str(when.date()), "posting_time": str(when.time()), "stock_uom": item.stock_uom,
        "selling_rate": match["selling_rate"]}


@frappe.whitelist()
def valuation_preview(session, item_code, warehouse, posting_date=None, posting_time=None):
    _manager()
    if not frappe.has_permission("Stock Reconciliation", "create"):
        frappe.throw(_("You cannot create a stock reconciliation."), frappe.PermissionError)
    return _target(session, item_code, warehouse, posting_date, posting_time)[1]


@frappe.whitelist()
def bulk_valuation_preview(session):
    doc = _scope(session)
    if not permissions.allowed(permissions.ITEM_STOCK_ADJUST) or not frappe.has_permission("Stock Reconciliation", "create"):
        frappe.throw(_("You cannot create a stock reconciliation."), frappe.PermissionError)
    items, skipped = [], []
    for candidate in _candidates(doc):
        try:
            stock = _target(session, candidate["item_code"], candidate["warehouse"])[1]
        except frappe.ValidationError as error:
            skipped.append({"item_code": candidate["item_code"], "warehouse": candidate["warehouse"], "reason": str(error)})
            continue
        selling = stock["selling_rate"]
        recorded = stock["valuation_rate"]
        if not math.isfinite(selling) or selling <= 0 or not math.isfinite(recorded) or stock["qty"] <= 0:
            skipped.append({"item_code": candidate["item_code"], "warehouse": candidate["warehouse"],
                            "reason": _("A positive selling price and positive historical stock are required.")})
            continue
        # Keep valid existing costs; only estimate missing or above-sale valuations.
        if recorded > 0 and recorded <= selling:
            continue
        stock["proposed_rate"] = selling * 0.7
        stock["value_change"] = stock["qty"] * (stock["proposed_rate"] - recorded)
        items.append(stock)
    return {"items": items, "skipped": skipped}


def _positive_rate(value):
    try:
        rate = float(value)
    except (TypeError, ValueError, OverflowError):
        rate = 0
    if not math.isfinite(rate) or rate <= 0:
        frappe.throw(_("Enter a valuation rate greater than zero."))
    return rate


def _snapshot_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        number = float("nan")
    if not math.isfinite(number):
        frappe.throw(_("Refresh the historical valuation preview."))
    return number


@frappe.whitelist(methods=["POST"])
def create_valuation_correction(session, item_code, warehouse, posting_date, posting_time,
                               valuation_rate, expected_qty, expected_rate, reason):
    _manager()
    if not frappe.has_permission("Stock Reconciliation", "create"):
        frappe.throw(_("You cannot create a stock reconciliation."), frappe.PermissionError)
    doc, stock = _target(session, item_code, warehouse, posting_date, posting_time)
    rate = _positive_rate(valuation_rate)
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        frappe.throw(_("Enter a reason of 1 to 500 characters."))
    if stock["qty"] <= 0:
        frappe.throw(_("There is no positive stock at this date. Review the incoming stock in ERPNext first."))
    if abs(stock["qty"] - _snapshot_number(expected_qty)) > 0.000001 or abs(stock["valuation_rate"] - _snapshot_number(expected_rate)) > 0.000001:
        frappe.throw(_("Stock valuation changed. Refresh the preview before creating the entry."))
    if abs(stock["valuation_rate"] - rate) < 0.000001:
        frappe.throw(_("The new valuation matches the recorded rate."))
    entry = frappe.get_doc({"doctype": "Stock Reconciliation", "purpose": "Stock Reconciliation",
        "company": _company(doc), "set_posting_time": 1, "posting_date": stock["posting_date"],
        "posting_time": stock["posting_time"], "items": [{"item_code": item_code, "warehouse": warehouse,
            "qty": stock["qty"], "valuation_rate": rate}]})
    entry.check_permission("create")
    entry.insert()
    entry.add_comment("Comment", "POS closing valuation correction: " + doc.name)
    entry.add_comment("Comment", "POS closing valuation baseline: " + str(stock["valuation_rate"]))
    entry.add_comment("Comment", reason.strip())
    audit.log("Closing valuation correction drafted", reference_doctype=entry.doctype, reference_name=entry.name,
              pos_profile=doc.pos_profile, detail="{}: {} / {}. {} → {}".format(doc.name, item_code, warehouse, stock["valuation_rate"], rate))
    return {"name": entry.name, "docstatus": cint(entry.docstatus), "qty": stock["qty"], "valuation_rate": rate}


@frappe.whitelist(methods=["POST"])
def submit_valuation_correction(session, name):
    _manager()
    from esafepos.api import register
    from esafepos.api.stock_app import _has_workflow

    locked = frappe.db.sql("select get_lock(%s, 0)", (register.CLOSING_LOCK,))
    if not locked or locked[0][0] != 1:
        frappe.throw(_("Closing is running. Wait for it to finish, then refresh."))
    try:
        # Lock the draft so double clicks/retries cannot submit it twice.
        entry = frappe.get_doc("Stock Reconciliation", name, for_update=True)
        entry.check_permission("read")
        entry.check_permission("write")
        entry.check_permission("submit")
        shift = frappe.get_doc("POS Register Session", session)
        shift.check_permission("read")
        permissions.assert_outlet(shift.pos_profile)
        marker = "POS closing valuation correction: " + shift.name
        if entry.company != _company(shift) or not frappe.db.exists("Comment", {"reference_doctype": entry.doctype,
                "reference_name": entry.name, "comment_type": "Comment", "content": marker}):
            frappe.throw(_("This correction does not belong to this shift."), frappe.PermissionError)
        if entry.docstatus == 1:
            return {"name": entry.name, "docstatus": 1}
        if entry.docstatus != 0 or _has_workflow("Stock Reconciliation"):
            frappe.throw(_("This entry needs review or workflow approval in ERPNext."))
        if len(entry.items) != 1:
            frappe.throw(_("Review this changed entry in ERPNext."))
        row = entry.items[0]
        doc, stock = _target(session, row.item_code, row.warehouse, str(entry.posting_date), str(entry.posting_time))
        _positive_rate(row.valuation_rate)
        if stock["qty"] <= 0 or abs(flt(row.qty) - stock["qty"]) > 0.000001:
            frappe.throw(_("Historical stock changed. Review the entry in ERPNext before submitting."))
        if not frappe.db.exists("Comment", {"reference_doctype": entry.doctype, "reference_name": entry.name,
                "comment_type": "Comment", "content": "POS closing valuation baseline: " + str(stock["valuation_rate"])}):
            frappe.throw(_("Historical valuation changed. Review the entry in ERPNext before submitting."))
        entry.submit()
        audit.log("Closing valuation correction submitted", reference_doctype=entry.doctype, reference_name=entry.name,
                  pos_profile=doc.pos_profile, detail=doc.name)
        # Persist before releasing the consolidation lock.
        frappe.db.commit()  # nosemgrep
        return {"name": entry.name, "docstatus": 1}
    except Exception:
        frappe.db.rollback()
        raise
    finally:
        register._release_lock()
