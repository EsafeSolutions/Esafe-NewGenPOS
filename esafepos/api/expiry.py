"""Maintain expiry dates on native ERPNext batches."""
import frappe
from frappe import _
from frappe.utils import getdate, nowdate, cint, flt


def batch_quantity(batch_no, warehouse, item_code, include_expired=False):
    import inspect
    from erpnext.stock.doctype.batch.batch import get_batch_qty

    args = {"batch_no": batch_no, "warehouse": warehouse, "item_code": item_code}
    parameters = inspect.signature(get_batch_qty).parameters
    if include_expired and "for_stock_levels" in parameters:
        args.update(for_stock_levels=True, ignore_reserved_stock=True)
    result = get_batch_qty(**args)
    # Older releases return a number; newer releases return batch rows.
    if isinstance(result, (list, tuple)):
        return sum(flt(row.get("qty")) for row in result)
    return flt(result)


def prepare_batch(item, batch_no, expiry_date=None, manufacturing_date=None, posting_date=None):
    if not item.has_batch_no:
        if expiry_date or manufacturing_date:
            frappe.throw(_("Expiry dates require a batch-tracked item. Configure the item in ERPNext first."))
        return
    batch_no = str(batch_no or "").strip()
    if not batch_no or len(batch_no) > 140:
        frappe.throw(_("Enter a batch number of at most 140 characters."))
    expiry = getdate(expiry_date) if expiry_date else None
    manufactured = getdate(manufacturing_date) if manufacturing_date else None
    posting = getdate(posting_date or nowdate())
    if expiry and expiry < posting:
        frappe.throw(_("Cannot receive an already expired batch."))
    if manufactured and manufactured > posting:
        frappe.throw(_("Manufacturing date cannot be after receipt date."))
    if expiry and manufactured and expiry < manufactured:
        frappe.throw(_("Expiry date cannot be before manufacturing date."))
    if frappe.db.exists("Batch", batch_no):
        batch = frappe.get_doc("Batch", batch_no)
        batch.check_permission("read")
        if batch.item != item.name or batch.disabled:
            frappe.throw(_("This batch is disabled or belongs to another item."))
        for field, value in (("expiry_date", expiry), ("manufacturing_date", manufactured)):
            if value and (not batch.get(field) or getdate(batch.get(field)) != value):
                frappe.throw(_("Existing batch dates differ. Review the batch in ERPNext."))
        if batch.expiry_date and getdate(batch.expiry_date) < posting:
            frappe.throw(_("Cannot receive an already expired batch."))
        if item.get("has_expiry_date") and not batch.expiry_date:
            frappe.throw(_("This item requires a batch expiry date."))
    else:
        if item.get("has_expiry_date") and not expiry:
            frappe.throw(_("Enter the batch expiry date."))
        batch = frappe.get_doc({"doctype": "Batch", "batch_id": batch_no, "item": item.name,
                               "expiry_date": expiry, "manufacturing_date": manufactured or posting})
        batch.check_permission("create")
        batch.insert()


@frappe.whitelist()
def stock_expiry(pos_profile, warning_days=30, start=0):
    from esafepos.api.items import _profile, _require, _can_view_stock, _warehouses
    profile = _profile(pos_profile)
    _require(_can_view_stock())
    warehouses = _warehouses(profile)
    days = max(0, min(3650, cint(warning_days)))
    start = max(0, cint(start))
    batches = frappe.get_list("Batch", filters={"expiry_date": ["is", "set"]},
        fields=["name", "item", "expiry_date", "manufacturing_date", "disabled"],
        order_by="expiry_date asc, name asc", limit_start=start, limit_page_length=100)
    today = getdate(nowdate())
    rows = []
    for batch in batches:
        item = frappe.get_doc("Item", batch.item)
        if not frappe.has_permission("Item", "read", doc=item):
            continue
        remaining = (getdate(batch.expiry_date) - today).days
        for warehouse in warehouses:
            qty = batch_quantity(batch.name, warehouse, batch.item, include_expired=True)
            if qty > 0:
                rows.append(dict(batch, warehouse=warehouse, qty=qty, days_remaining=remaining,
                    status="Expired" if remaining < 0 else "Expiring soon" if remaining <= days else "Valid"))
    return {"rows": rows, "next_start": start + 100 if len(batches) == 100 else None,
            "as_of": str(today), "warning_days": days}


@frappe.whitelist()
def sale_batches(pos_profile, item_code):
    from esafepos.api.permissions import assert_outlet

    assert_outlet(pos_profile)
    profile = frappe.get_doc("POS Profile", pos_profile)
    profile.check_permission("read")
    item = frappe.get_doc("Item", item_code)
    item.check_permission("read")
    if not item.has_batch_no:
        return []
    batches = frappe.get_list("Batch", filters={"item": item_code, "disabled": 0},
        fields=["name", "expiry_date"], order_by="expiry_date asc, name asc", limit_page_length=0)
    result = []
    for batch in batches:
        if batch.expiry_date and getdate(batch.expiry_date) < getdate(nowdate()):
            continue
        if item.get("has_expiry_date") and not batch.expiry_date:
            continue
        qty = batch_quantity(batch.name, profile.warehouse, item_code)
        if qty > 0:
            result.append(dict(batch, qty=qty))
    return sorted(result, key=lambda row: (not row["expiry_date"], str(row["expiry_date"] or ""), row["name"]))


def validate_line_batch(item_code, batch_no, warehouse, qty):
    if not frappe.get_cached_value("Item", item_code, "has_batch_no"):
        if batch_no:
            frappe.throw(_("This item does not use batch tracking."))
        return
    if not batch_no:
        frappe.throw(_("Select a batch for {0} before payment.").format(item_code))
    # Concurrent POS submissions must not both consume the same last units.
    frappe.db.sql("select name from `tabBatch` where name=%s for update", (batch_no,))
    batch = frappe.get_doc("Batch", batch_no)
    batch.check_permission("read")
    if batch.item != item_code or batch.disabled:
        frappe.throw(_("Select an enabled batch for this item."))
    if batch.expiry_date and getdate(batch.expiry_date) < getdate(nowdate()):
        frappe.throw(_("This batch has expired and cannot be sold."))
    if not batch.expiry_date and frappe.get_cached_value("Item", item_code, "has_expiry_date"):
        frappe.throw(_("This batch requires an expiry date."))
    if flt(qty) > batch_quantity(batch_no, warehouse, item_code) + 0.000001:
        frappe.throw(_("The selected batch has insufficient stock. Reduce quantity or select another batch."))


def validate_sale_expiry(doc, method=None):
    """Check actual selected lots, including bundles, immediately before submit."""
    if doc.get("is_return"):
        return
    batches = set()
    for row in doc.get("items") or []:
        if row.get("batch_no"):
            batches.add(row.batch_no)
        if row.get("serial_and_batch_bundle"):
            bundle = frappe.get_doc("Serial and Batch Bundle", row.serial_and_batch_bundle)
            batches.update(entry.batch_no for entry in bundle.entries if entry.batch_no)
    for name in batches:
        batch = frappe.get_doc("Batch", name)
        if batch.disabled:
            frappe.throw(_("Batch {0} is disabled.").format(name))
        if batch.expiry_date and getdate(batch.expiry_date) < getdate(doc.posting_date):
            frappe.throw(_("Batch {0} has expired and cannot be sold.").format(name))
        if not batch.expiry_date and frappe.get_cached_value("Item", batch.item, "has_expiry_date"):
            frappe.throw(_("Batch {0} requires an expiry date before selling.").format(name))
