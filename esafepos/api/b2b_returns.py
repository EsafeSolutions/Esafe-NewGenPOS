"""Partial B2B credit notes. ERPNext owns tax, stock and ledger posting."""
import math

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from esafepos.api import permissions
from esafepos.api.b2b import context, document, data, identity, previous, lock_customer, serialize, audit
from esafepos.b2b_rules import number


def _source(pos_profile, invoice, lock=False):
    profile, currency = context(pos_profile)
    if not permissions.can_return():
        frappe.throw(_("Return permission is required."), frappe.PermissionError)
    if not frappe.get_meta("Sales Invoice").has_field("update_outstanding_for_self"):
        frappe.throw(_("Reusable linked credit notes require ERPNext 14 or newer. Ask your administrator to review the native return workflow."))
    source = document(pos_profile, "Sales Invoice", invoice, lock=lock)
    if source.docstatus != 1 or cint(source.get("is_return")) or cint(source.get("is_pos")) or cint(source.get("is_consolidated")) or source.currency != currency:
        frappe.throw(_("Choose a submitted company-currency sales invoice. POS receipts and credit notes cannot be returned here."))
    account_currency = source.get("party_account_currency") or frappe.get_cached_value("Account", source.debit_to, "account_currency")
    if account_currency != currency:
        frappe.throw(_("Use ERPNext for a return with a foreign-currency receivable account."))
    if source.get("esafepos_b2b_profile") and source.esafepos_b2b_profile != pos_profile:
        frappe.throw(_("Switch to the invoice outlet before returning items."))
    return source


def _remaining(source, exclude=None):
    # Query all submitted returns, including ones made outside B2B. SQL reads
    # quantities only after authorizing the original invoice, never other parties.
    rows = frappe.db.sql("""select i.sales_invoice_item, i.item_code, i.uom, i.conversion_factor,
            i.qty from `tabSales Invoice Item` i join `tabSales Invoice` s on s.name=i.parent
            where s.docstatus=1 and s.is_return=1 and s.return_against=%s and s.name!=%s""",
            (source.name, exclude or ""), as_dict=True)
    result = {row.name: max(0, flt(row.qty)) for row in source.items}
    for returned in rows:
        candidates = [row for row in source.items if row.name == returned.sales_invoice_item] if returned.sales_invoice_item else [
            row for row in source.items if row.item_code == returned.item_code]
        if not returned.sales_invoice_item and len(candidates) > 1:
            candidates = [row for row in candidates if row.uom == returned.uom and
                          abs((flt(row.conversion_factor) or 1) - (flt(returned.conversion_factor) or 1)) < 0.0000001]
        if len(candidates) != 1:
            frappe.throw(_("An earlier return has no unambiguous original line reference. Review it in ERPNext before returning more items."))
        # Convert legacy alternate-unit returns only when their original line
        # is unambiguous. Guessing across differently priced lines can over-credit.
        left = abs(flt(returned.qty)) * (flt(returned.conversion_factor) or 1)
        for row in candidates:
            factor = flt(row.conversion_factor) or 1
            take = min(result[row.name], left / factor)
            result[row.name] -= take
            left -= take * factor
        if left > 0.0000001:
            frappe.throw(_("Earlier returns exceed the original line quantity. Review the return history in ERPNext."))
    return result


def _policy(source, selected, pos_profile, approval=None):
    approver = None
    if approval:
        from esafepos.api.approval_requests import validate_return
        approver = validate_return(approval, source.name)
    settings = frappe.get_cached_doc("EsafePOS Settings")
    days = cint(settings.get("return_window_days"))
    age = (getdate(nowdate()) - getdate(source.posting_date)).days
    if cint(settings.get("restrict_returns_to_window")) and days > 0 and age > days and not approver and not permissions.can_exceed_return_window():
        frappe.throw(_("This invoice is outside the return window. Enter an approved Return request or ask an authorized manager."))
    from esafepos.return_restrictions import assert_returnable
    items = []
    for row in selected:
        item = frappe.get_cached_doc("Item", row.item_code)
        items.append({"item_code": row.item_code, "item_group": item.get("item_group"), "brand": item.get("brand"),
                      "tags": [tag.strip() for tag in str(item.get("_user_tags") or "").split(",") if tag.strip()]})
    assert_returnable(items, pos_profile, approved=bool(approver))


@frappe.whitelist()
def returnable_items(pos_profile, invoice):
    source = _source(pos_profile, invoice)
    remaining = _remaining(source)
    result = []
    for row in source.items:
        item = frappe.get_cached_doc("Item", row.item_code)
        result.append({"name": row.name, "item_code": row.item_code, "item_name": row.item_name,
                       "qty": row.qty, "remaining": remaining[row.name], "uom": row.uom, "rate": row.rate,
                       "serial_no": row.get("serial_no") or "", "batch_no": row.get("batch_no") or "",
                       "has_serial_no": cint(item.get("has_serial_no")), "has_batch_no": cint(item.get("has_batch_no"))})
    return {"items": result, "currency": source.currency, "today": nowdate(), "update_stock": cint(source.get("update_stock")),
            "delivery_notes": sorted(set(row.delivery_note for row in source.items if row.get("delivery_note")))}


def _build(pos_profile, invoice, payload):
    from esafepos.erpnext_compat import make_return_doc
    source = _source(pos_profile, invoice)
    selected = data(payload.get("items"), list)
    if not selected or len(selected) > 200:
        frappe.throw(_("Select between 1 and 200 invoice lines to return."))
    date = getdate(payload.get("posting_date") or nowdate())
    if date > getdate(nowdate()) or date < getdate(source.posting_date):
        frappe.throw(_("The return date must be between the invoice date and today."))
    reason = str(payload.get("reason") or "").strip()
    if not reason or len(reason) > 1000:
        frappe.throw(_("Enter a return reason of up to 1000 characters."))
    available, chosen = _remaining(source), {}
    original = {row.name: row for row in source.items}
    for row in selected:
        name = row.get("name")
        if name not in original or name in chosen:
            frappe.throw(_("Select each original invoice line once."))
        try:
            qty = float(number(row.get("qty"), "return quantity", positive=True))
        except ValueError as error:
            frappe.throw(str(error))
        if qty > available[name] + 0.0000001:
            frappe.throw(_("The return exceeds the quantity still available on {0}.").format(original[name].item_name))
        chosen[name] = dict(row, qty=qty)
    _policy(source, [original[name] for name in chosen], pos_profile, payload.get("approval_request"))
    doc = make_return_doc("Sales Invoice", source.name)
    doc.check_permission("create")
    kept = []
    for row in doc.items:
        name = row.get("sales_invoice_item")
        if name not in chosen:
            continue
        selected = chosen[name]
        row.qty = -selected["qty"]
        row.stock_qty = row.qty * (flt(row.conversion_factor) or 1)
        # Keep original unit, warehouse and pricing. Native validation owns
        # serial/batch identity and stock availability, including v15 bundles.
        row.warehouse = original[name].warehouse
        if selected.get("serial_no") or selected.get("batch_no"):
            row.serial_and_batch_bundle, row.use_serial_batch_fields = None, 1
            row.serial_no = str(selected.get("serial_no") or "")
            row.batch_no = selected.get("batch_no") or original[name].get("batch_no")
        kept.append(row)
    if len(kept) != len(chosen):
        frappe.throw(_("A selected line is no longer returnable. Refresh the invoice."))
    doc.set("items", kept)
    ratio = sum(abs(flt(row.qty) * flt(row.rate)) for row in kept) / (sum(abs(flt(row.qty) * flt(row.rate)) for row in source.items) or 1)
    doc.discount_amount = -abs(flt(source.get("discount_amount"))) * ratio
    for index, tax in enumerate(doc.get("taxes") or []):
        if tax.charge_type == "Actual":
            tax.tax_amount = -abs(flt(source.taxes[index].tax_amount)) * ratio
    doc.is_pos, doc.is_return, doc.update_outstanding_for_self = 0, 1, 1
    doc.update_stock = cint(source.get("update_stock"))
    doc.posting_date, doc.due_date = str(date), str(date)
    doc.remarks = reason
    doc.esafepos_return_reason = reason
    doc.esafepos_b2b_profile, doc.pos_profile = pos_profile, pos_profile
    doc.esafepos_invoice_origin = "Customer Invoice"
    doc.esafepos_b2b_approval = payload.get("approval_request") or None
    doc.esafepos_b2b_approved_percent = 0
    doc.esafepos_b2b_manual = "[]"
    doc.set("payments", [])
    doc.set("advances", [])
    doc.allocate_advances_automatically = 0
    doc.paid_amount, doc.base_paid_amount, doc.write_off_amount, doc.base_write_off_amount = 0, 0, 0, 0
    _reset_return_loyalty(doc, source)
    doc.run_method("calculate_taxes_and_totals")
    return doc


@frappe.whitelist()
def preview_return(pos_profile, invoice, payload):
    return serialize(_build(pos_profile, invoice, data(payload)))


@frappe.whitelist(methods=["POST"])
def save_return(pos_profile, invoice, payload, expected_total, idempotency_key):
    payload = data(payload)
    source = _source(pos_profile, invoice)
    lock_customer(source.customer)
    _source(pos_profile, invoice, lock=True)
    key, fingerprint = identity(idempotency_key, {"invoice": invoice, "return": payload, "total": expected_total})
    prior = previous("Sales Invoice", key, fingerprint, pos_profile)
    if prior:
        return serialize(prior)
    doc = _build(pos_profile, invoice, payload)
    _review_total(doc, expected_total)
    doc.esafepos_b2b_key, doc.esafepos_b2b_hash = key, fingerprint
    doc.insert()
    _review_total(doc, expected_total)
    audit("Save B2B credit note", doc, pos_profile)
    return serialize(doc)


def _review_total(doc, expected):
    try:
        reviewed = float(number(expected, "reviewed credit"))
    except ValueError as error:
        frappe.throw(str(error))
    if not math.isfinite(flt(doc.grand_total)) or flt(doc.grand_total) > 0.00001 or abs(abs(flt(doc.grand_total)) - reviewed) > 0.00001:
        frappe.throw(_("The credit amount changed. Review the return again."))


def _reset_return_loyalty(doc, source):
    # A return reverses the original earning through ERPNext; it is not a new
    # redemption. Customer/profile defaults can otherwise enroll an old sale's
    # return and make native posting look up a missing original program.
    doc.loyalty_program = source.get("loyalty_program") or None
    doc.redeem_loyalty_points = 0
    doc.loyalty_points, doc.loyalty_amount = 0, 0
    doc.loyalty_redemption_account, doc.loyalty_redemption_cost_center = None, None


def prepare_return_loyalty(doc, method=None):
    """Repair existing B2B drafts before native loyalty validation, also in Desk."""
    if not cint(doc.get("is_return")) or not doc.get("esafepos_b2b_key") or not doc.get("esafepos_b2b_profile"):
        return
    source = _source(doc.esafepos_b2b_profile, doc.return_against)
    _reset_return_loyalty(doc, source)


def validate_return(doc, method=None):
    """Protect B2B return drafts submitted from either POS or native Desk."""
    if not cint(doc.get("is_return")) or not doc.get("esafepos_b2b_key") or not doc.get("esafepos_b2b_profile"):
        return
    source = _source(doc.esafepos_b2b_profile, doc.return_against)
    lock_customer(source.customer)
    source = _source(doc.esafepos_b2b_profile, doc.return_against, lock=True)
    if doc.customer != source.customer or doc.company != source.company or doc.currency != source.currency or doc.debit_to != source.debit_to or cint(doc.is_pos):
        frappe.throw(_("The credit note must belong to its original customer and company."))
    if not cint(doc.get("update_outstanding_for_self")) or cint(doc.update_stock) != cint(source.update_stock):
        frappe.throw(_("Keep this credit available for reconciliation and preserve the invoice stock setting."))
    if getdate(doc.posting_date) < getdate(source.posting_date) or getdate(doc.posting_date) > getdate(nowdate()):
        frappe.throw(_("Choose a valid return posting date."))
    available, original, seen = _remaining(source, doc.name), {row.name: row for row in source.items}, set()
    for row in doc.items:
        name = row.get("sales_invoice_item")
        qty = -flt(row.qty)
        if name not in original or name in seen or not math.isfinite(qty) or qty <= 0 or qty > available[name] + 0.0000001:
            frappe.throw(_("A returned line exceeds its remaining original quantity. Refresh the source invoice."))
        sold = original[name]
        if row.item_code != sold.item_code or row.uom != sold.uom or abs(flt(row.rate) - flt(sold.rate)) > 0.00001:
            frappe.throw(_("Preserve the original item, unit and discounted rate on the credit note."))
        if abs((flt(row.conversion_factor) or 1) - (flt(sold.conversion_factor) or 1)) > 0.0000001 or (cint(doc.update_stock) and row.warehouse != sold.warehouse):
            frappe.throw(_("Preserve the original conversion factor and return warehouse."))
        seen.add(name)
    if not seen:
        frappe.throw(_("Select at least one return line."))
    _policy(source, doc.items, doc.esafepos_b2b_profile, doc.get("esafepos_b2b_approval"))
    if doc.flags.get("b2b_reviewed_credit") is not None:
        _review_total(doc, doc.flags.b2b_reviewed_credit)
    _reset_return_loyalty(doc, source)


def consume_approval(doc, method=None):
    if cint(doc.get("is_return")) and doc.get("esafepos_b2b_key") and doc.get("esafepos_b2b_approval"):
        from esafepos.api.approval_requests import consume
        consume(doc.esafepos_b2b_approval, "Sales Invoice: " + doc.name)


@frappe.whitelist(methods=["POST"])
def submit_return(pos_profile, name, modified, expected_total):
    doc = document(pos_profile, "Sales Invoice", name)
    doc.check_permission("submit")
    if not cint(doc.get("is_return")) or not doc.get("esafepos_b2b_key"):
        frappe.throw(_("Choose a B2B credit note draft."))
    if doc.get("esafepos_b2b_profile") != pos_profile:
        frappe.throw(_("Switch to the credit note outlet before submitting it."))
    lock_customer(doc.customer)
    frappe.db.sql("select name from `tabSales Invoice` where name=%s for update", (name,))
    doc = document(pos_profile, "Sales Invoice", name)
    if doc.docstatus == 1:
        return serialize(doc)
    if doc.docstatus != 0 or str(doc.modified) != str(modified):
        frappe.throw(_("This credit note changed. Reopen it before submitting."))
    _review_total(doc, expected_total)
    doc.flags.b2b_reviewed_credit = expected_total
    validate_return(doc)
    doc.submit()
    audit("Submit B2B credit note", doc, pos_profile)
    return serialize(doc)
