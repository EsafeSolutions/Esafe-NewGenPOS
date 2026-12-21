"""Simple buying at the POS, backed by native ERPNext stock and accounting."""

import hashlib
import json
import math
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from esafepos.api import permissions
from esafepos.features import enabled


CAPABILITY = "Manage buying and suppliers"
MAX_ROWS = 200


def can_buy():
    return bool(enabled("enable_buying") and permissions.allowed(CAPABILITY)
                and frappe.has_permission("Supplier", "read")
                and frappe.has_permission("Purchase Invoice", "read"))


def _context(pos_profile):
    if not can_buy():
        frappe.throw(_("Buying is disabled or your account does not have buying access."), frappe.PermissionError)
    permissions.assert_outlet(pos_profile)
    profile = frappe.get_cached_doc("POS Profile", pos_profile)
    return profile, frappe.get_cached_value("Company", profile.company, "default_currency")


def _require(doctype, action):
    if not frappe.has_permission(doctype, action):
        frappe.throw(_("You do not have {0} permission on {1}.").format(action, doctype), frappe.PermissionError)


def _rows(value, label):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            frappe.throw(_("Invalid {0}.").format(label))
    if not isinstance(value, list) or len(value) > MAX_ROWS or any(not isinstance(row, dict) for row in value):
        frappe.throw(_("Enter at most {0} valid {1}.").format(MAX_ROWS, label))
    return value


def _number(value, label, positive=True):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        frappe.throw(_("Enter a valid {0}.").format(label))
    if not math.isfinite(number) or number < 0 or (positive and number == 0):
        frappe.throw(_("Enter a valid {0}.").format(label))
    return number


def _date(value, label):
    try:
        return str(getdate(value))
    except (ValueError, TypeError, OverflowError):
        frappe.throw(_("Enter a valid {0}.").format(label))


def _supplier(name, lock=False):
    doc = frappe.get_doc("Supplier", name)
    doc.check_permission("read")
    if doc.disabled:
        frappe.throw(_("This supplier is disabled."))
    if lock:
        # Serializes retries and concurrent POS settlements for this supplier.
        frappe.db.sql("select name from `tabSupplier` where name = %s for update", (name,))
    return doc


def _account(name, company, currency, types=None):
    doc = frappe.get_doc("Account", name)
    doc.check_permission("read")
    if doc.company != company or doc.is_group or doc.disabled or (doc.account_currency or currency) != currency:
        frappe.throw(_("Choose an enabled {0} account in {1}.").format(currency, company))
    if types and doc.account_type not in types:
        frappe.throw(_("Choose a {0} account.").format(" / ".join(types)))
    return doc


def _payable(supplier, company, currency):
    from erpnext.accounts.party import get_party_account

    name = get_party_account("Supplier", supplier, company)
    _account(name, company, currency, ("Payable",))
    return name


def _identity(doctype, key, payload):
    key = str(key or "").strip()
    if not key or len(key) > 100:
        frappe.throw(_("A valid request ID is required. Reopen the form and try again."))
    if not frappe.get_meta(doctype).has_field("esafepos_buying_key"):
        frappe.throw(_("Run the EsafePOS site migration before using Buying."))
    identity = hashlib.sha256((frappe.session.user + ":" + doctype + ":" + key).encode()).hexdigest()
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()
    return identity, fingerprint


def _previous(doctype, identity, fingerprint, company=None):
    name = frappe.db.get_value(doctype, {"esafepos_buying_key": identity}, "name")
    if not name:
        return None
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")
    if doc.esafepos_buying_hash != fingerprint or (company and doc.company != company):
        frappe.throw(_("This request ID was already used for different details."))
    expected = 0 if doctype == "Supplier" else 1
    if doc.docstatus != expected:
        frappe.throw(_("The earlier document is no longer active. Review it in ERPNext."))
    return doc


def _submit(doc, identity, fingerprint, profile, expected_return_review=None):
    from esafepos.api.stock_app import _has_workflow

    if _has_workflow(doc.doctype):
        frappe.throw(_("This document requires an approval workflow. Create it in ERPNext."))
    doc.check_permission("create")
    doc.check_permission("submit")
    doc.esafepos_buying_key = identity
    doc.esafepos_buying_hash = fingerprint
    doc.esafepos_buying_profile = profile.name
    doc.insert()
    if expected_return_review and _return_review_hash(_return_review(doc)) != expected_return_review:
        frappe.throw(_("Return totals changed during validation. Review the return again before submitting."))
    doc.submit()
    return doc


def _summary(doc):
    return {"name": doc.name, "doctype": doc.doctype, "docstatus": doc.docstatus,
            "grand_total": doc.get("grand_total"), "outstanding_amount": doc.get("outstanding_amount"),
            "paid_amount": doc.get("paid_amount"), "currency": doc.get("currency"),
            "credit_applied": doc.get("esafepos_supplier_credit_applied") or 0,
            "allocated_amount": doc.get("total_debit") if doc.doctype == "Journal Entry" else None}


@frappe.whitelist()
def options(pos_profile):
    profile, currency = _context(pos_profile)
    has = frappe.has_permission
    can_create_item = bool(permissions.allowed(permissions.ITEM_CREATE)
                           and has("Item", "read") and has("Item", "create")
                           and has("Item Group", "read") and has("UOM", "read"))
    can_edit_prices = bool(can_create_item and permissions.allowed(permissions.ITEM_PRICE_EDIT)
                           and has("Item Price", "create") and has("Item Price", "read")
                           and has("Price List", "read"))
    selling_lists = frappe.get_list("Price List", filters={"name": profile.get("selling_price_list"),
                                    "enabled": 1, "selling": 1}, fields=["name", "currency"],
                                   limit_page_length=1) if can_edit_prices and profile.get("selling_price_list") else []
    accounts = frappe.get_list("Account", filters={"company": profile.company, "is_group": 0, "disabled": 0},
                               fields=["name", "account_type", "account_currency", "root_type"], limit_page_length=0) if has("Account", "read") else []
    accounts = [row for row in accounts if (row.account_currency or currency) == currency]
    modes = []
    available_modes = frappe.get_list("Mode of Payment", filters={"enabled": 1, "type": ["in", ["Cash", "Bank"]]},
                                      fields=["name", "type"], order_by="name", limit_page_length=0) if has("Mode of Payment", "read") else []
    for mode in available_modes:
        account = frappe.db.get_value("Mode of Payment Account", {"parent": mode.name, "company": profile.company}, "default_account")
        if any(row.name == account and row.account_type == mode.type for row in accounts):
            modes.append({"name": mode.name, "type": mode.type, "account": account})
    return {"company": profile.company, "currency": currency, "today": nowdate(),
            "warehouse": profile.warehouse,
            "warehouses": frappe.get_list("Warehouse", filters={"company": profile.company, "is_group": 0, "disabled": 0},
                                           pluck="name", order_by="name", limit_page_length=0) if has("Warehouse", "read") else [],
            "cost_accounts": [row.name for row in accounts if row.root_type == "Expense" and row.account_type not in ("Cost of Goods Sold",)],
            "tax_accounts": [row.name for row in accounts if row.account_type == "Tax"],
            "payment_modes": modes,
            "supplier_groups": frappe.get_list("Supplier Group", filters={"is_group": 0}, pluck="name", limit_page_length=0) if has("Supplier Group", "read") else [],
            "can_create_supplier": bool(has("Supplier", "create") and has("Supplier Group", "read")),
            "can_create_item": can_create_item,
            "can_edit_prices": can_edit_prices,
            "selling_price_list": selling_lists[0] if selling_lists else None,
            "item_groups": frappe.get_list("Item Group", filters={"is_group": 0}, pluck="name",
                                           order_by="name", limit_page_length=0) if can_create_item else [],
            "stock_uoms": frappe.get_list("UOM", pluck="name", order_by="name",
                                          limit_page_length=0) if can_create_item else [],
            "can_read_orders": bool(has("Purchase Order", "read")),
            "can_create_invoice": bool(has("Purchase Invoice", "create") and has("Purchase Invoice", "submit") and has("Account", "read") and has("Warehouse", "read") and has("Item", "read")),
            "can_apply_credit": bool(all(has("Journal Entry", action) for action in ("read", "write", "create", "submit")) and has("Account", "read")),
            "can_pay": bool(has("Payment Entry", "read") and has("Payment Entry", "create") and has("Payment Entry", "submit") and has("Account", "read") and has("Mode of Payment", "read"))}


@frappe.whitelist()
def search_suppliers(pos_profile, search="", start=0):
    _context(pos_profile)
    filters = {"disabled": 0}
    query = str(search or "").strip()[:100]
    return frappe.get_list("Supplier", filters=filters,
                           or_filters={"supplier_name": ["like", "%" + query + "%"], "name": ["like", "%" + query + "%"]} if query else None,
                           fields=["name", "supplier_name", "supplier_group"], order_by="supplier_name asc, name asc",
                           limit_start=max(0, cint(start)), limit_page_length=30)


@frappe.whitelist(methods=["POST"])
def create_supplier(pos_profile, supplier_name, supplier_group, idempotency_key):
    _context(pos_profile)
    _require("Supplier", "create")
    supplier_name = str(supplier_name or "").strip()
    if not supplier_name or len(supplier_name) > 140:
        frappe.throw(_("Enter a supplier name of at most 140 characters."))
    group = frappe.get_doc("Supplier Group", supplier_group)
    group.check_permission("read")
    if group.is_group:
        frappe.throw(_("Choose a supplier group without child groups."))
    identity, fingerprint = _identity("Supplier", idempotency_key, {"name": supplier_name, "group": supplier_group})
    doc = _previous("Supplier", identity, fingerprint)
    if not doc:
        doc = frappe.get_doc({"doctype": "Supplier", "supplier_name": supplier_name, "supplier_group": supplier_group,
                              "supplier_type": "Company", "esafepos_buying_key": identity, "esafepos_buying_hash": fingerprint})
        doc.check_permission("create")
        doc.insert()
    return {"name": doc.name, "supplier_name": doc.supplier_name, "supplier_group": doc.supplier_group}


@frappe.whitelist()
def search_items(pos_profile, search=""):
    _context(pos_profile)
    query = str(search or "").strip()[:100]
    if not query:
        return []
    return frappe.get_list("Item", filters={"disabled": 0, "is_purchase_item": 1, "has_variants": 0,
                                            "is_fixed_asset": 0},
                           or_filters={"name": ["like", "%" + query + "%"], "item_name": ["like", "%" + query + "%"]},
                           fields=["name", "item_name", "stock_uom", "is_stock_item", "last_purchase_rate", "has_serial_no", "has_batch_no", "has_expiry_date", "esafepos_supplier_warranty_days"],
                           order_by="item_name", limit_page_length=20)


def _invoice_rows(profile, supplier, outstanding=False, start=0):
    filters = {"company": profile.company, "supplier": supplier, "docstatus": 1}
    if outstanding:
        filters.update({"is_return": 0, "outstanding_amount": [">", 0]})
    return frappe.get_list("Purchase Invoice", filters=filters,
                           fields=["name", "posting_date", "due_date", "bill_no", "grand_total", "outstanding_amount", "currency", "credit_to", "status", "is_return"],
                           order_by="posting_date asc, name asc" if outstanding else "posting_date desc, name desc",
                           limit_start=max(0, cint(start)), limit_page_length=0 if outstanding else 50)


@frappe.whitelist()
def supplier_account(pos_profile, supplier, start=0):
    from esafepos.erpnext_compat import sum_fields

    profile, currency = _context(pos_profile)
    _supplier(supplier)
    balance = None
    if frappe.has_permission("GL Entry", "read"):
        totals = frappe.get_list("GL Entry", filters={"company": profile.company, "party_type": "Supplier", "party": supplier, "is_cancelled": 0},
                                 fields=sum_fields("credit", "debit"), order_by="", limit_page_length=1)
        balance = flt(totals[0].credit) - flt(totals[0].debit) if totals else 0
    open_invoices = _invoice_rows(profile, supplier, outstanding=True)
    payments = []
    if frappe.has_permission("Payment Entry", "read"):
        payment_fields = ["name", "posting_date", "payment_type", "mode_of_payment", "paid_amount", "paid_from_account_currency", "reference_no", "reference_date", "clearance_date"]
        if frappe.get_meta("Payment Entry").has_field("esafepos_supplier_payment_method"):
            payment_fields.append("esafepos_supplier_payment_method")
        payments = frappe.get_list("Payment Entry", filters={"company": profile.company, "party_type": "Supplier", "party": supplier, "docstatus": 1},
                                    fields=payment_fields,
                                    order_by="posting_date desc, name desc", limit_page_length=50)
    return {"currency": currency, "balance": balance, "open_invoices": open_invoices,
            "invoices": _invoice_rows(profile, supplier, start=start), "payments": payments,
            "credit_adjustments": frappe.get_list("Journal Entry", filters={"company": profile.company,
                "esafepos_buying_supplier": supplier}, fields=["name", "posting_date", "total_debit", "user_remark", "docstatus"],
                order_by="creation desc", limit_page_length=50) if frappe.has_permission("Journal Entry", "read")
                and frappe.get_meta("Journal Entry").has_field("esafepos_buying_supplier") else [],
            "credits": frappe.get_list("Purchase Invoice", filters={"company": profile.company,
                "supplier": supplier, "docstatus": 1, "outstanding_amount": ["<", 0]},
                fields=["name", "posting_date", "currency", "outstanding_amount", "credit_to", "is_return"],
                order_by="posting_date asc, name asc", limit_page_length=0)}


@frappe.whitelist()
def check_invoice_reference(pos_profile, supplier, bill_no):
    profile, currency = _context(pos_profile)
    _supplier(supplier)
    reference = str(bill_no or "").strip()[:140]
    if not reference:
        return []
    return frappe.get_list("Purchase Invoice", filters={"company": profile.company, "supplier": supplier,
        "bill_no": reference, "docstatus": ["in", [0, 1]]}, fields=["name", "docstatus"], limit_page_length=5)


def _supplier_warranty_days(row, item=None):
    if row.get("esafepos_supplier_warranty_override") or row.get("esafepos_supplier_warranty_days") is not None:
        return cint(row.get("esafepos_supplier_warranty_days"))
    item = item or frappe.get_doc("Item", row.item_code)
    item.check_permission("read")
    return cint(item.get("esafepos_supplier_warranty_days"))


@frappe.whitelist()
def invoice_details(pos_profile, name):
    profile, currency = _context(pos_profile)
    doc = frappe.get_doc("Purchase Invoice", name)
    doc.check_permission("read")
    if doc.company != profile.company:
        frappe.throw(_("This invoice belongs to another company."), frappe.PermissionError)
    return {**_summary(doc), "supplier": doc.supplier, "bill_no": doc.bill_no,
            "posting_date": doc.posting_date, "update_stock": doc.update_stock, "is_return": doc.is_return,
            "items": [{"name": row.name, "item_code": row.item_code, "item_name": row.item_name, "qty": row.qty,
                       "serial_no": row.get("serial_no"), "batch_no": row.get("batch_no"),
                       "supplier_warranty_days": _supplier_warranty_days(row),
                       "uom": row.uom, "rate": row.rate, "amount": row.amount, "valuation_rate": row.valuation_rate,
                       "stock_qty": row.stock_qty, "warehouse": row.warehouse} for row in doc.items],
            "costs": [{"name": row.name, "charge_type": row.charge_type, "rate": row.rate,
                       "description": row.description, "amount": row.tax_amount, "category": row.category} for row in doc.taxes]}


@frappe.whitelist(methods=["POST"])
def create_invoice(pos_profile, supplier, items, warehouse, idempotency_key, costs=None,
                   bill_no=None, bill_date=None, posting_date=None, due_date=None, apply_available_credit=0):
    profile, currency = _context(pos_profile)
    _require("Purchase Invoice", "create")
    _require("Purchase Invoice", "submit")
    apply_available_credit = bool(cint(apply_available_credit))
    if apply_available_credit:
        _require_credit_allocation()
        if not frappe.get_meta("Purchase Invoice").has_field("esafepos_supplier_credit_applied"):
            frappe.throw(_("Run the EsafePOS site migration before applying supplier credits."))
    items = _rows(items, "items")
    costs = _rows(costs or [], "additional costs")
    identity, fingerprint = _identity("Purchase Invoice", idempotency_key,
        {"profile": pos_profile, "supplier": supplier, "items": items, "costs": costs, "warehouse": warehouse,
         "bill_no": bill_no, "bill_date": bill_date, "posting_date": posting_date, "due_date": due_date,
         "apply_available_credit": apply_available_credit})
    _supplier(supplier, lock=True)
    prior = _previous("Purchase Invoice", identity, fingerprint, profile.company)
    if prior:
        return _summary(prior)
    if bill_no and check_invoice_reference(pos_profile, supplier, bill_no):
        frappe.throw(_("An invoice with this supplier reference already exists. Review the supplier history before adding it again."))
    if not items:
        frappe.throw(_("Add at least one item."))
    posting = _date(posting_date or nowdate(), "posting date")
    due = _date(due_date or posting, "due date")
    if due < posting:
        frappe.throw(_("Due date cannot be before the posting date."))
    wh = frappe.get_doc("Warehouse", warehouse)
    wh.check_permission("read")
    if wh.company != profile.company or wh.is_group or wh.disabled:
        frappe.throw(_("Choose an enabled warehouse in this company."))
    rows = []
    for row in items:
        item = frappe.get_doc("Item", row.get("item_code"))
        item.check_permission("read")
        if item.disabled or not item.is_purchase_item or item.has_variants or item.is_fixed_asset:
            frappe.throw(_("Use ERPNext for disabled, template, asset items."))
        if any(cost.get("kind", "valuation") == "valuation" for cost in costs) and not item.is_stock_item:
            frappe.throw(_("Valuation costs require stock items on every invoice line."))
        rows.append({"item_code": item.name, "qty": _number(row.get("qty"), "quantity"),
                     "rate": _number(row.get("rate"), "purchase rate"), "uom": item.stock_uom,
                     "conversion_factor": 1, "warehouse": warehouse, "cost_center": profile.cost_center})
    from esafepos.api.expiry import prepare_batch

    seen_serials = set()
    for raw, detail in zip(items, rows):
        item = frappe.get_doc("Item", raw.get("item_code"))
        if raw.get("supplier_warranty_days") is not None:
            days = _number(raw["supplier_warranty_days"], "supplier warranty days", positive=False)
            if days != int(days) or days > 36500:
                frappe.throw(_("Supplier warranty must be whole days between 0 and 36500."))
            if not frappe.get_meta("Purchase Invoice Item").has_field("esafepos_supplier_warranty_days"):
                frappe.throw(_("Run the EsafePOS site migration before recording supplier warranty."))
            detail["esafepos_supplier_warranty_days"] = int(days)
            detail["esafepos_supplier_warranty_override"] = 1
        prepare_batch(item, raw.get("batch_no"), raw.get("expiry_date"), raw.get("manufacturing_date"), posting)
        if item.has_serial_no:
            if not isinstance(raw.get("serial_no"), str):
                frappe.throw(_("Enter received serial numbers as one per line."))
            serials = [value.strip() for value in raw["serial_no"].splitlines() if value.strip()]
            if detail["qty"] != len(serials) or len(serials) != len(set(serials)) or seen_serials.intersection(serials):
                frappe.throw(_("Enter one unique serial number for each received unit."))
            seen_serials.update(serials)
            detail["serial_no"] = "\n".join(serials)
            if frappe.get_meta("Purchase Invoice Item").has_field("use_serial_batch_fields"):
                detail["use_serial_batch_fields"] = 1
        elif raw.get("serial_no"):
            frappe.throw(_("This item does not use serial tracking."))
        if item.has_batch_no:
            detail["batch_no"] = str(raw.get("batch_no") or "").strip()
            if frappe.get_meta("Purchase Invoice Item").has_field("use_serial_batch_fields"):
                detail["use_serial_batch_fields"] = 1
    taxes = []
    for row in costs:
        kind = row.get("kind", "valuation")
        if kind not in ("valuation", "tax"):
            frappe.throw(_("Choose a valuation cost or tax charge."))
        account = _account(row.get("account"), profile.company, currency)
        if kind == "valuation" and account.root_type != "Expense":
            frappe.throw(_("Select an expense account for additional valuation costs."))
        if kind == "tax" and account.account_type != "Tax":
            frappe.throw(_("Select a tax account for a tax-only charge."))
        description = str(row.get("description") or "").strip()
        if not description or len(description) > 140:
            frappe.throw(_("Enter a cost description of at most 140 characters."))
        taxes.append({"charge_type": "Actual", "account_head": account.name,
                      "description": description, "tax_amount": _number(row.get("amount"), "additional cost"),
                      "category": "Valuation and Total" if kind == "valuation" else "Total",
                      "add_deduct_tax": "Add", "cost_center": profile.cost_center})
    doc = frappe.get_doc({"doctype": "Purchase Invoice", "supplier": supplier, "company": profile.company,
                          "currency": currency, "conversion_rate": 1, "party_account_currency": currency,
                          "credit_to": _payable(supplier, profile.company, currency),
                          "posting_date": posting, "due_date": due, "bill_no": str(bill_no or "").strip()[:140],
                          "bill_date": _date(bill_date, "supplier invoice date") if bill_date else None,
                          "update_stock": 1, "set_warehouse": warehouse, "cost_center": profile.cost_center,
                          "is_paid": 0, "ignore_pricing_rule": 1, "disable_rounded_total": 1,
                          "items": rows, "taxes": taxes})
    doc.run_method("set_missing_values")
    # Supplier defaults must not silently add a second tax template or change
    # the payable currency in this deliberately company-currency workflow.
    doc.set("taxes", taxes)
    doc.currency = currency
    doc.conversion_rate = 1
    doc = _submit(doc, identity, fingerprint, profile)
    if apply_available_credit:
        applied = _apply_available_supplier_credit(profile, supplier, currency, doc, idempotency_key)
        doc.db_set("esafepos_supplier_credit_applied", applied, update_modified=False)
        doc.reload()
    return _summary(doc)


def _allocate(invoices, selected, amount, currency):
    chosen = set(selected)
    by_name = {row.name: row for row in invoices}
    if not chosen or chosen - set(by_name):
        frappe.throw(_("Select unpaid invoices and refresh their balances."))
    rows = [row for row in invoices if row.name in chosen]
    if any(row.currency != currency for row in rows) or len({row.credit_to for row in rows}) != 1:
        frappe.throw(_("Pay invoices in the company currency on the same payable account."))
    available = sum(Decimal(str(row.outstanding_amount)) for row in rows)
    remaining = Decimal(str(amount))
    if remaining > available:
        frappe.throw(_("The payment exceeds the selected invoices' outstanding balance. Refresh and try again."))
    references = []
    for row in rows:
        take = min(Decimal(str(row.outstanding_amount)), remaining)
        if take > 0:
            references.append({"reference_doctype": "Purchase Invoice", "reference_name": row.name, "allocated_amount": float(take)})
            remaining -= take
    return rows[0].credit_to, references


@frappe.whitelist(methods=["POST"])
def pay_supplier(pos_profile, supplier, invoices, amount, payment_method, mode_of_payment,
                 idempotency_key, reference_no=None, reference_date=None, posting_date=None):
    profile, currency = _context(pos_profile)
    for action in ("read", "create", "submit"):
        _require("Payment Entry", action)
    selected = _rows(invoices, "invoice selections")
    names = [row.get("name") for row in selected]
    if any(not isinstance(name, str) or not name for name in names) or len(set(names)) != len(names):
        frappe.throw(_("Choose each invoice only once."))
    amount = _number(amount, "payment amount")
    identity, fingerprint = _identity("Payment Entry", idempotency_key,
        {"profile": pos_profile, "supplier": supplier, "invoices": names, "amount": amount,
         "method": payment_method, "mode": mode_of_payment, "reference": reference_no,
         "reference_date": reference_date, "posting_date": posting_date})
    _supplier(supplier, lock=True)
    prior = _previous("Payment Entry", identity, fingerprint, profile.company)
    if prior:
        return _summary(prior)
    if payment_method not in ("Cash", "Bank Transfer", "Cheque"):
        frappe.throw(_("Choose cash, bank transfer or cheque."))
    mode = frappe.get_doc("Mode of Payment", mode_of_payment)
    mode.check_permission("read")
    expected_type = "Cash" if payment_method == "Cash" else "Bank"
    if not mode.enabled or mode.type != expected_type:
        frappe.throw(_("Select a compatible enabled payment mode."))
    paid_from = frappe.db.get_value("Mode of Payment Account", {"parent": mode.name, "company": profile.company}, "default_account")
    _account(paid_from, profile.company, currency, (expected_type,))
    if payment_method != "Cash" and (not str(reference_no or "").strip() or not reference_date):
        frappe.throw(_("Enter the cheque or transfer reference and its date."))
    posting = _date(posting_date or nowdate(), "payment date")
    # Native ERPNext may also settle these invoices. Lock their current rows,
    # then read fresh outstanding amounts before building the references.
    for name in sorted(names):
        frappe.db.sql("select name from `tabPurchase Invoice` where name = %s for update", (name,))
    open_rows = _invoice_rows(profile, supplier, outstanding=True)
    paid_to, references = _allocate(open_rows, names, amount, currency)
    _account(paid_to, profile.company, currency, ("Payable",))
    for row in references:
        invoice = frappe.get_doc("Purchase Invoice", row["reference_name"])
        invoice.check_permission("read")
        if str(invoice.posting_date) > posting:
            frappe.throw(_("The payment date cannot be before an allocated invoice."))
    doc = frappe.get_doc({"doctype": "Payment Entry", "payment_type": "Pay", "party_type": "Supplier", "party": supplier,
                          "company": profile.company, "posting_date": posting, "mode_of_payment": mode.name,
                          "paid_from": paid_from, "paid_to": paid_to, "paid_from_account_currency": currency,
                          "paid_to_account_currency": currency, "paid_amount": amount, "received_amount": amount,
                          "source_exchange_rate": 1, "target_exchange_rate": 1,
                          "reference_no": str(reference_no or "").strip()[:140],
                          "reference_date": _date(reference_date, "reference date") if reference_date else None,
                          "cost_center": profile.cost_center, "references": references,
                          "esafepos_supplier_payment_method": payment_method})
    return _summary(_submit(doc, identity, fingerprint, profile))


@frappe.whitelist(methods=["POST"])
def return_to_supplier(pos_profile, supplier, invoice, items, idempotency_key, posting_date=None,
                       charges=None, preview=0, review_hash=None, return_type="standard"):
    """Native debit note: stock leaves the warehouse and reduces supplier payable."""
    from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import make_debit_note

    profile, currency = _context(pos_profile)
    _require("Purchase Invoice", "create")
    _require("Purchase Invoice", "submit")
    if return_type not in ("standard", "warranty"):
        frappe.throw(_("Choose a valid supplier return type."))
    selected = _rows(items, "return items")
    charges = _rows(charges or [], "return charges")
    preview = bool(cint(preview))
    identity, fingerprint = _identity("Purchase Invoice", idempotency_key,
        {"profile": pos_profile, "supplier": supplier, "invoice": invoice,
         "items": selected, "charges": charges, "posting_date": posting_date, "operation": "supplier_return", "return_type": return_type})
    _supplier(supplier, lock=True)
    prior = _previous("Purchase Invoice", identity, fingerprint, profile.company)
    if prior:
        return _summary(prior)
    frappe.db.sql("select name from `tabPurchase Invoice` where name = %s for update", (invoice,))
    source = frappe.get_doc("Purchase Invoice", invoice)
    source.check_permission("read")
    if (source.company != profile.company or source.supplier != supplier or source.docstatus != 1
            or source.is_return or not source.update_stock or source.currency != currency):
        frappe.throw(_("Choose a submitted stock purchase invoice for this supplier and company currency."))
    posting = _date(posting_date or nowdate(), "return date")
    if posting < str(source.posting_date):
        frappe.throw(_("Return date cannot be before the purchase date."))
    originals = {row.name: row for row in source.items}
    returned = {}
    previous_returns = []
    for previous in frappe.get_all("Purchase Invoice", filters={"return_against": invoice,
            "company": profile.company, "supplier": supplier, "is_return": 1, "docstatus": 1}, pluck="name", limit_page_length=0):
        prior_return = frappe.get_doc("Purchase Invoice", previous)
        prior_return.check_permission("read")
        previous_returns.append(prior_return)
        for row in prior_return.items:
            key = row.get("purchase_invoice_item")
            returned[key] = returned.get(key, 0) + abs(flt(row.qty))
    quantities = {}
    for raw in selected:
        name = raw.get("name")
        if name not in originals or name in quantities:
            frappe.throw(_("Choose each original purchase row only once."))
        qty = _number(raw.get("qty"), "return quantity")
        if qty > flt(originals[name].qty) - returned.get(name, 0):
            frappe.throw(_("Return quantity exceeds the remaining purchase quantity."))
        item = frappe.get_doc("Item", originals[name].item_code)
        item.check_permission("read")
        if return_type == "warranty":
            days = _supplier_warranty_days(originals[name], item)
            if days <= 0 or (getdate(posting) - getdate(source.posting_date)).days > days:
                frappe.throw(_("This item has no active supplier warranty on the return date."))
        wh = frappe.get_doc("Warehouse", originals[name].warehouse)
        wh.check_permission("read")
        if wh.company != profile.company or wh.disabled or wh.is_group:
            frappe.throw(_("The original warehouse is not available for returns."))
        if item.has_serial_no:
            from esafepos.api.warranties import row_serials

            serials = [value.strip() for value in str(raw.get("serial_no") or "").splitlines() if value.strip()]
            if len(serials) != qty * flt(originals[name].get("conversion_factor") or 1) or len(set(serials)) != len(serials) or not set(serials).issubset(row_serials(originals[name])):
                frappe.throw(_("Enter unique serial numbers from this purchase, one per returned unit."))
        batches = {originals[name].get("batch_no")} - {None, ""}
        if originals[name].get("serial_and_batch_bundle"):
            bundle = frappe.get_doc("Serial and Batch Bundle", originals[name].serial_and_batch_bundle)
            batches.update(entry.batch_no for entry in bundle.entries if entry.get("batch_no"))
        if item.has_batch_no and raw.get("batch_no") not in batches:
            # Multiple source batches can be returned as separate native ERPNext rows.
            frappe.throw(_("Enter a batch received on this purchase row."))
        quantities[name] = (qty, raw)
    if not quantities:
        frappe.throw(_("Select at least one product to return."))
    doc = make_debit_note(source.name)
    kept = []
    for row in doc.items:
        original = row.get("purchase_invoice_item")
        if original not in quantities:
            continue
        qty, raw = quantities[original]
        row.qty = -qty
        if originals[original].get("uom"):
            row.uom = originals[original].uom
            row.conversion_factor = flt(originals[original].get("conversion_factor") or 1)
            row.rate = originals[original].rate
        row.stock_qty = -qty * flt(row.conversion_factor or 1)
        row.received_qty = -qty
        row.received_stock_qty = row.stock_qty
        row.rejected_qty = 0
        row.serial_and_batch_bundle = None
        row.serial_no = str(raw.get("serial_no") or "").strip()
        row.batch_no = str(raw.get("batch_no") or originals[original].get("batch_no") or "").strip()
        if frappe.get_meta("Purchase Invoice Item").has_field("use_serial_batch_fields"):
            row.use_serial_batch_fields = 1
        kept.append(row)
    if len(kept) != len(quantities):
        frappe.throw(_("Some rows are no longer returnable. Review the purchase in ERPNext."))
    if return_type == "warranty":
        doc.remarks = "Supplier warranty return against {0}. {1}".format(source.name, doc.get("remarks") or "")
    doc.set("items", kept)
    doc.posting_date = posting
    doc.set_posting_time = 1
    doc.due_date = posting
    doc.update_stock = 1
    # Keep the debit note independently refundable, including on unpaid purchases.
    doc.update_outstanding_for_self = 1
    doc.disable_rounded_total = 1
    doc.is_paid = 0
    doc.paid_amount = 0
    doc.base_paid_amount = 0
    doc.write_off_amount = 0
    doc.base_write_off_amount = 0
    _return_charges(source, doc, quantities, charges)
    doc.run_method("calculate_taxes_and_totals")
    _check_return_charge_caps(source, doc, previous_returns)
    review = _return_review(doc)
    digest = _return_review_hash(review)
    if preview:
        return dict(review, review_hash=digest)
    if review_hash and review_hash != digest:
        frappe.throw(_("Return totals changed. Review the return again before submitting."))
    return _summary(_submit(doc, identity, fingerprint, profile, expected_return_review=digest))


def _return_review(doc):
    return {"grand_total": doc.get("grand_total"), "currency": doc.get("currency"),
            "net_total": doc.get("net_total"), "charges": [
                {"description": row.description, "amount": row.tax_amount, "category": row.category}
                for row in doc.get("taxes") or []]}


def _return_review_hash(review):
    return hashlib.sha256(json.dumps(review, sort_keys=True, default=str).encode()).hexdigest()


def _charge_key(row):
    return tuple(row.get(field) or "" for field in
                 ("account_head", "charge_type", "category", "add_deduct_tax"))


def _charge_totals(rows):
    totals = {}
    for row in rows:
        key = _charge_key(row)
        totals[key] = totals.get(key, Decimal("0")) + abs(Decimal(str(flt(row.get("tax_amount")))))
    return totals


def _return_charges(source, doc, quantities, charges):
    overrides = {}
    actuals = {row.name: row for row in source.taxes if row.charge_type == "Actual"}
    for raw in charges:
        name = raw.get("name")
        if name not in actuals or name in overrides:
            frappe.throw(_("Choose each original fixed charge only once."))
        overrides[name] = _number(raw.get("amount"), "credited charge", positive=False)
    # Fixed charges default to the share of original net item value being returned.
    original_value = sum(abs(flt(row.get("net_amount") if row.get("net_amount") is not None
                                 else flt(row.get("rate")) * flt(row.qty))) for row in source.items)
    returned_value = sum(abs(flt(row.get("net_amount") if row.get("net_amount") is not None
                                 else flt(row.get("rate")) * flt(row.qty))) * quantities[row.name][0] / flt(row.qty)
                         for row in source.items if row.name in quantities)
    ratio = returned_value / original_value if original_value else 0
    if not flt(source.get("additional_discount_percentage")):
        doc.discount_amount = -abs(flt(source.get("discount_amount"))) * ratio
    if len(doc.get("taxes") or []) != len(source.taxes):
        frappe.throw(_("The purchase charge structure changed. Reload the invoice."))
    for original, target in zip(source.taxes, doc.get("taxes") or []):
        if original.charge_type == "Actual":
            amount = overrides.get(original.name, abs(flt(original.tax_amount)) * ratio)
            if amount > abs(flt(original.tax_amount)):
                frappe.throw(_("Credited charge exceeds the original purchase charge."))
            target.tax_amount = -amount if flt(original.tax_amount) >= 0 else amount
    # Native calculations retain percentage, inclusive and compound tax rules.


def _check_return_charge_caps(source, doc, previous_returns):
    allowed = _charge_totals(source.taxes)
    used = _charge_totals([row for previous in previous_returns for row in previous.get("taxes") or []])
    current = _charge_totals(doc.get("taxes") or [])
    for key, amount in current.items():
        # Tolerate floating-point noise, never an extra currency unit.
        remaining = allowed.get(key, Decimal("0")) - used.get(key, Decimal("0"))
        if amount > remaining + Decimal("0.000001"):
            frappe.throw(_("Tax or freight credit exceeds the remaining original charge. Adjust fixed charges and review again."))


@frappe.whitelist(methods=["POST"])
def receive_supplier_refund(pos_profile, supplier, invoice, amount, mode_of_payment,
                            idempotency_key, posting_date=None, register_session=None):
    profile, currency = _context(pos_profile)
    for action in ("read", "create", "submit"):
        _require("Payment Entry", action)
    amount = _number(amount, "cash refund amount")
    posting = _date(posting_date or nowdate(), "refund date")
    identity, fingerprint = _identity("Payment Entry", idempotency_key,
        {"operation": "supplier_refund", "profile": pos_profile, "supplier": supplier,
         "invoice": invoice, "amount": amount, "mode": mode_of_payment,
         "posting": posting_date, "register": register_session})
    _supplier(supplier, lock=True)
    prior = _previous("Payment Entry", identity, fingerprint, profile.company)
    if prior:
        return _summary(prior)
    frappe.db.sql("select name from `tabPurchase Invoice` where name = %s for update", (invoice,))
    credit = frappe.get_doc("Purchase Invoice", invoice)
    credit.check_permission("read")
    if (credit.company != profile.company or credit.supplier != supplier or credit.docstatus != 1
            or credit.currency != currency or flt(credit.outstanding_amount) >= 0
            or Decimal(str(amount)) > -Decimal(str(credit.outstanding_amount))):
        frappe.throw(_("Refund exceeds the available supplier credit. Refresh the supplier account."))
    if posting < str(credit.posting_date):
        frappe.throw(_("Refund date cannot be before the credit date."))
    mode = frappe.get_doc("Mode of Payment", mode_of_payment)
    mode.check_permission("read")
    if not mode.enabled or mode.type != "Cash":
        frappe.throw(_("Choose an enabled cash payment mode for the supplier refund."))
    account = frappe.db.get_value("Mode of Payment Account", {"parent": mode.name,
                                  "company": profile.company}, "default_account")
    _account(account, profile.company, currency, ("Cash",))
    _account(credit.credit_to, profile.company, currency, ("Payable",))
    doc = frappe.get_doc({"doctype": "Payment Entry", "payment_type": "Receive", "party_type": "Supplier",
        "party": supplier, "company": profile.company, "posting_date": posting, "mode_of_payment": mode.name,
        "paid_from": credit.credit_to, "paid_to": account, "paid_from_account_currency": currency,
        "paid_to_account_currency": currency, "paid_amount": amount, "received_amount": amount,
        "source_exchange_rate": 1, "target_exchange_rate": 1, "cost_center": profile.cost_center,
        "esafepos_supplier_payment_method": "Cash", "references": [{"reference_doctype": "Purchase Invoice",
        "reference_name": credit.name, "allocated_amount": -amount}]})
    precision = doc.precision("paid_amount") if hasattr(doc, "precision") else 2
    if amount != flt(amount, precision):
        frappe.throw(_("Enter the refund amount using the cash account currency precision."))
    if register_session and amount != flt(amount, 2):
        frappe.throw(_("Till cash movements support amounts with at most two decimal places."))
    if register_session:
        from esafepos.api.register import _drawer_mode, add_cash_movement

        session = frappe.get_doc("POS Register Session", register_session)
        session.check_permission("write")
        drawer_mode = _drawer_mode(pos_profile)
        drawer_account = frappe.db.get_value("Mode of Payment Account", {"parent": drawer_mode,
                                             "company": profile.company}, "default_account")
        if session.pos_profile != pos_profile or account != drawer_account:
            frappe.throw(_("Choose the current till's cash account to record cash entering its drawer."))
        # Same request transaction: a failure rolls back both receipt and drawer movement.
        add_cash_movement(register_session, "Cash In", amount, reason="Supplier refund: " + invoice)
    return _summary(_submit(doc, identity, fingerprint, profile))



def _require_credit_allocation():
    for action in ("read", "write", "create", "submit"):
        _require("Journal Entry", action)
    _require("Account", "read")


@frappe.whitelist(methods=["POST"])
def apply_supplier_credit(pos_profile, supplier, credit, allocations, idempotency_key, posting_date=None):
    """Balance payable references through the native debit-note journal convention."""
    profile, currency = _context(pos_profile)
    _require_credit_allocation()
    if not isinstance(credit, str) or not credit.strip() or len(credit) > 140:
        frappe.throw(_("Choose a valid supplier credit invoice."))
    selections = _rows(allocations, "credit allocations")
    if not selections:
        frappe.throw(_("Choose at least one unpaid purchase invoice."))
    names = [row.get("name") for row in selections]
    if any(not isinstance(name, str) or not name for name in names) or len(set(names)) != len(names) or credit in names:
        frappe.throw(_("Choose each unpaid invoice only once, separately from the credit."))
    posting = _date(posting_date or nowdate(), "credit adjustment date")
    identity, fingerprint = _identity("Journal Entry", idempotency_key,
        {"operation": "supplier_credit", "profile": pos_profile, "supplier": supplier, "credit": credit,
         "allocations": selections, "posting_date": posting_date})
    _supplier(supplier, lock=True)
    prior = _previous("Journal Entry", identity, fingerprint, profile.company)
    if prior:
        return _summary(prior)
    for name in sorted(set(names + [credit])):
        frappe.db.sql("select name from `tabPurchase Invoice` where name = %s for update", (name,))
    source = frappe.get_doc("Purchase Invoice", credit)
    source.check_permission("read")
    if (source.company != profile.company or source.supplier != supplier or source.currency != currency
            or source.docstatus != 1 or flt(source.outstanding_amount) >= 0):
        frappe.throw(_("Choose available supplier credit in this company and currency."))
    _account(source.credit_to, profile.company, currency, ("Payable",))
    precision = source.precision("outstanding_amount") if hasattr(source, "precision") else 2
    total = Decimal("0")
    accounts = []
    for selected in selections:
        target = frappe.get_doc("Purchase Invoice", selected["name"])
        target.check_permission("read")
        amount = _number(selected.get("amount"), "credit allocation")
        if amount != flt(amount, precision):
            frappe.throw(_("Enter allocations using the invoice currency precision."))
        if (target.company != profile.company or target.supplier != supplier or target.currency != currency
                or target.docstatus != 1 or target.is_return or target.credit_to != source.credit_to
                or Decimal(str(amount)) > Decimal(str(target.outstanding_amount))):
            frappe.throw(_("Allocation exceeds an unpaid invoice balance, or the supplier, currency or payable account differs. Refresh and try again."))
        if posting < str(target.posting_date) or posting < str(source.posting_date):
            frappe.throw(_("Credit adjustment date cannot be before either purchase document."))
        total += Decimal(str(amount))
        accounts.append({"account": source.credit_to, "party_type": "Supplier", "party": supplier,
            "reference_type": "Purchase Invoice", "reference_name": target.name,
            "debit_in_account_currency": amount, "credit_in_account_currency": 0,
            "exchange_rate": 1, "cost_center": profile.cost_center})
    if total > -Decimal(str(source.outstanding_amount)):
        frappe.throw(_("Allocation exceeds the available supplier credit. Refresh and try again."))
    accounts.append({"account": source.credit_to, "party_type": "Supplier", "party": supplier,
        "reference_type": "Purchase Invoice", "reference_name": source.name,
        "credit_in_account_currency": float(total), "debit_in_account_currency": 0,
        "exchange_rate": 1, "cost_center": profile.cost_center})
    doc = frappe.get_doc({"doctype": "Journal Entry", "voucher_type": "Debit Note", "company": profile.company,
        "posting_date": posting, "multi_currency": 0, "accounts": accounts, "esafepos_buying_supplier": supplier,
        "user_remark": "Supplier credit {0} allocated to {1}".format(credit, ", ".join(names))})
    return _summary(_submit(doc, identity, fingerprint, profile))


def _apply_available_supplier_credit(profile, supplier, currency, invoice, request_key):
    posting = max(nowdate(), str(invoice.posting_date))
    credits = frappe.get_list("Purchase Invoice", filters={"company": profile.company, "supplier": supplier,
        "docstatus": 1, "currency": currency, "credit_to": invoice.credit_to, "outstanding_amount": ["<", 0],
        "posting_date": ["<=", posting]}, fields=["name"], order_by="posting_date asc, name asc", limit_page_length=0)
    total = Decimal("0")
    for candidate in credits:
        # Fresh balances after each native journal, never the values shown when the form opened.
        current = frappe.get_doc("Purchase Invoice", invoice.name)
        available = frappe.get_doc("Purchase Invoice", candidate.name)
        current.check_permission("read")
        available.check_permission("read")
        amount = min(Decimal(str(current.outstanding_amount)), -Decimal(str(available.outstanding_amount)))
        if Decimal(str(current.outstanding_amount)) <= 0:
            break
        if amount <= 0:
            continue
        key = hashlib.sha256((str(request_key) + ":supplier-credit:" + candidate.name).encode()).hexdigest()
        apply_supplier_credit(profile.name, supplier, candidate.name,
            [{"name": invoice.name, "amount": float(amount)}], key, posting_date=posting)
        total += amount
    return float(total)


@frappe.whitelist()
def supplier_credit_adjustment_details(pos_profile, name):
    profile, currency = _context(pos_profile)
    _require("Journal Entry", "read")
    doc = frappe.get_doc("Journal Entry", name)
    doc.check_permission("read")
    if doc.company != profile.company or not doc.get("esafepos_buying_supplier"):
        frappe.throw(_("Choose a supplier credit adjustment in this company."), frappe.PermissionError)
    _supplier(doc.esafepos_buying_supplier)
    return {"name": doc.name, "posting_date": doc.posting_date, "docstatus": doc.docstatus,
            "supplier": doc.esafepos_buying_supplier, "currency": currency,
            "allocations": [{"invoice": row.reference_name, "amount": row.debit_in_account_currency}
                            for row in doc.accounts if flt(row.debit_in_account_currency) > 0],
            "credit": next((row.reference_name for row in doc.accounts if flt(row.credit_in_account_currency) > 0), None),
            "amount": doc.total_debit}
