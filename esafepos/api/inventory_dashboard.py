"""Inventory valuation workspace shared by the POS and installable phone app.

Valuations are warehouse costs, not Item master defaults. Corrections retain
ledger quantity and go through native Stock Reconciliation validation/accounting.
"""
import hashlib
import json
import math
from datetime import timedelta
from uuid import uuid4

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate, now_datetime

from esafepos.api import permissions
from esafepos.api.items import _profile, _require, _warehouses, _can_view_stock, _can_adjust_stock, _stock_item

PAGE_SIZE = 50
MAX_ADJUSTMENTS = 100
PREVIEW_TTL = 900


def can_view():
    return bool(_can_view_stock() and permissions.can_see_profit() and frappe.has_permission("Item", "read"))


def _scope(pos_profile, warehouse="", write=False):
    _require(can_view())
    profile = _profile(pos_profile)
    if write:
        _require(permissions.is_manager() and _can_adjust_stock() and frappe.has_permission("Stock Ledger Entry", "read"))
    warehouses = _warehouses(profile)
    if warehouse:
        _require(warehouse in warehouses)
        warehouses = [warehouse]
    return profile, warehouses


@frappe.whitelist()
def bootstrap():
    _require(can_view())
    from esafepos.api import session
    profiles = [p for p in (session._user_profiles() or []) if permissions.can_use_outlet(p)]
    return {"profiles": profiles, "today": nowdate()}


@frappe.whitelist()
def workspace(pos_profile):
    profile, unused = _scope(pos_profile)
    from esafepos.api.session import get_user_permissions

    access = get_user_permissions()
    return {"user": frappe.session.user, "permissions": {key: access.get(key) for key in
            ("edit_items", "stock_count", "warranties", "inventory_dashboard")},
            "currency": frappe.get_cached_value("Company", profile.company, "default_currency"),
            "price_list": profile.selling_price_list, "company": profile.company}


@frappe.whitelist()
def item_check(pos_profile, search="", warehouse="", price_list="", start=0, company=None):
    profile, warehouses = _scope(pos_profile)
    from esafepos.api.dashboard_items import lookup

    return lookup({"access": {"stock": True, "profit": True}, "profiles": [profile],
                   "companies": [profile.company]}, pos_profile=pos_profile, company=company,
                  search=search, warehouse=warehouse, price_list=price_list, start=start,
                  warehouse_scope=warehouses)


@frappe.whitelist()
def item_stock(pos_profile, item_code):
    _scope(pos_profile)
    from esafepos.api.items import warehouse_stock

    result = warehouse_stock(pos_profile, item_code)
    result["can_adjust"] = bool(result["can_adjust"] and permissions.is_manager()
                                and frappe.has_permission("Stock Ledger Entry", "read"))
    return result


@frappe.whitelist(methods=["POST"])
def set_item_quantity(pos_profile, item_code, warehouse, qty, expected_qty, reason, valuation_rate=None):
    _scope(pos_profile, warehouse, write=True)
    from esafepos.api.items import adjust_stock

    return adjust_stock(pos_profile, item_code, warehouse, qty, expected_qty, reason,
                        valuation_rate=valuation_rate, include_snapshot=1)


def _prices(profile, items, include_zero=False):
    """Today's generic stock-unit list prices, converted to company currency."""
    from esafepos import currency
    base = currency.company_currency(profile.company)
    price_currency = currency.list_currency(profile.selling_price_list)
    result = {"prices": {}, "currency": base, "price_list": profile.selling_price_list,
              "price_currency": price_currency, "exchange_rate": None}
    if not items or not price_currency or not frappe.has_permission("Item Price", "read"):
        return result
    price_list = frappe.get_cached_value("Price List", profile.selling_price_list, ["enabled", "selling"], as_dict=True)
    if not price_list or not cint(price_list.enabled) or not cint(price_list.selling):
        return result
    try:
        rate = currency.current_rate(price_currency, base)
    except Exception:
        # Missing FX must not prevent a manual company-currency correction.
        frappe.clear_last_message()
        return result
    if not math.isfinite(rate) or rate <= 0:
        return result
    result["exchange_rate"] = rate
    rows = frappe.get_list("Item Price", filters={
        "item_code": ["in", list(items)], "price_list": profile.selling_price_list,
        "selling": 1, "customer": ["is", "not set"], "supplier": ["is", "not set"],
        "batch_no": ["is", "not set"], "packing_unit": ["in", [0, 1]],
    }, fields=["item_code", "uom", "price_list_rate", "valid_from", "valid_upto"],
        order_by="valid_from asc, modified asc", limit_page_length=0)
    today = getdate(nowdate())
    for row in rows:
        if ((row.uom and row.uom != items[row.item_code].stock_uom)
                or (row.valid_from and getdate(row.valid_from) > today)
                or (row.valid_upto and getdate(row.valid_upto) < today)):
            continue
        price = flt(row.price_list_rate) * rate
        if math.isfinite(price) and (price >= 0 if include_zero else price > 0):
            result["prices"][row.item_code] = flt(price, 6)
    return result


def _buying_rates(profile, items):
    """Latest submitted company purchase price, in base currency per stock unit.

    Item.last_purchase_rate is global across companies, so its currency cannot
    safely be assumed on a multi-company site. Resolve the originating buying
    row instead and retain its provenance for preview/submission checks.
    """
    from frappe.utils import get_datetime
    currency = frappe.get_cached_value("Company", profile.company, "default_currency")
    result = {"rates": {}, "sources": {}, "currency": currency}
    if not items:
        return result
    # Otherwise a newer hidden invoice could be silently replaced by an older
    # receipt. Cost visibility alone does not grant access to buying documents.
    for doctype in ("Purchase Receipt", "Purchase Invoice"):
        _require(frappe.has_permission(doctype, "read"))
    latest = {}
    for doctype in ("Purchase Receipt", "Purchase Invoice"):
        child = doctype + " Item"
        fields = ["name", "parent", "item_code", "base_net_rate", "conversion_factor", "stock_uom", "idx"]
        if frappe.get_meta(child).has_field("is_free_item"):
            fields.append("is_free_item")
        lines = frappe.get_all(child, filters={"parenttype": doctype, "item_code": ["in", list(items)],
            "qty": [">", 0]}, fields=fields, limit_page_length=0)
        parents = sorted({line.parent for line in lines})
        if not parents:
            continue
        fields = ["name", "posting_date", "posting_time", "creation", "modified"]
        if frappe.get_meta(doctype).has_field("is_internal_supplier"):
            fields.append("is_internal_supplier")
        headers = frappe.get_list(doctype, filters={"name": ["in", parents], "company": profile.company,
            "docstatus": 1, "is_return": 0, "posting_date": ["<=", nowdate()]},
            fields=fields, limit_page_length=0)
        by_name = {header.name: header for header in headers}
        for line in lines:
            header = by_name.get(line.parent)
            if not header or header.get("is_internal_supplier") or line.get("is_free_item"):
                continue
            factor, base_rate = flt(line.conversion_factor), flt(line.base_net_rate)
            if (line.stock_uom != items[line.item_code].stock_uom or not math.isfinite(factor)
                    or factor <= 0 or not math.isfinite(base_rate) or base_rate <= 0):
                continue
            when = get_datetime("{} {}".format(header.posting_date, header.posting_time or "00:00:00"))
            if when > now_datetime():
                continue
            rate = flt(base_rate / factor, 6)
            if not math.isfinite(rate) or rate <= 0:
                continue
            order = (str(when), str(header.creation), doctype, header.name, cint(line.idx), line.name)
            if line.item_code in latest and order <= latest[line.item_code]:
                continue
            latest[line.item_code] = order
            result["rates"][line.item_code] = rate
            result["sources"][line.item_code] = {"doctype": doctype, "name": header.name,
                "line": line.name, "posting_date": str(header.posting_date), "posting_time": str(header.posting_time or "00:00:00"),
                "modified": str(header.modified), "company": profile.company, "currency": currency,
                "base_net_rate": base_rate, "conversion_factor": factor, "stock_uom": line.stock_uom, "rate": rate}
    return result


def _rows(pos_profile, warehouse="", search="", valuation="all", stock="positive", start=0, limit=PAGE_SIZE):
    profile, warehouses = _scope(pos_profile, warehouse)
    if valuation not in ("all", "zero", "positive", "negative") or stock not in ("all", "positive"):
        frappe.throw(_("Choose a valid stock and valuation filter."))
    if not isinstance(search, str) or len(search) > 140:
        frappe.throw(_("Search with up to 140 characters."))
    filters = {"is_stock_item": 1, "has_variants": 0}
    options = {}
    if search.strip():
        options["or_filters"] = {"name": ["like", "%" + search.strip() + "%"],
                                 "item_name": ["like", "%" + search.strip() + "%"]}
    items = frappe.get_list("Item", filters=filters,
        fields=["name", "item_name", "stock_uom", "disabled", "has_serial_no", "has_batch_no"],
        limit_page_length=0, **options)
    by_code = {item.name: item for item in items}
    bins = []
    if warehouses and by_code:
        filters = {"warehouse": ["in", warehouses], "item_code": ["in", list(by_code)]}
        if valuation != "all":
            filters["valuation_rate"] = [{"zero": "=", "positive": ">", "negative": "<"}[valuation], 0]
        if stock == "positive":
            filters["actual_qty"] = [">", 0]
        bins = frappe.get_list("Bin", filters=filters,
            fields=["item_code", "warehouse", "actual_qty", "valuation_rate", "stock_value"],
            order_by="item_code asc, warehouse asc", limit_start=max(0, cint(start)), limit_page_length=limit + 1)
    has_more = len(bins) > limit
    bins = bins[:limit]
    pricing = _prices(profile, {row.item_code: by_code[row.item_code] for row in bins})
    rows = []
    for row in bins:
        item = by_code[row.item_code]
        row.update({"item_name": item.item_name, "stock_uom": item.stock_uom,
            "selling_price": pricing["prices"].get(row.item_code), "disabled": bool(item.disabled),
            "tracked": bool(item.has_serial_no or item.has_batch_no)})
        rows.append(row)
    return profile, rows, has_more, pricing, warehouses


@frappe.whitelist()
def inventory(pos_profile, warehouse="", search="", valuation="all", stock="positive", start=0):
    profile, rows, more, pricing, _selected = _rows(pos_profile, warehouse, search, valuation, stock, start)
    from esafepos.api.stock_app import _has_workflow
    return {"rows": rows, "has_more": more, "page_size": PAGE_SIZE,
        "warehouses": _warehouses(profile), "company": profile.company,
        "currency": pricing["currency"], "price_list": pricing["price_list"],
        "price_currency": pricing["price_currency"], "exchange_rate": pricing["exchange_rate"],
        "can_adjust": bool(permissions.is_manager() and _can_adjust_stock()
            and frappe.has_permission("Stock Ledger Entry", "read") and not _has_workflow("Stock Reconciliation")),
        "can_move": bool(frappe.has_permission("Stock Ledger Entry", "read"))}


@frappe.whitelist()
def missing_item_valuations(pos_profile, search="", start=0):
    """Inspect Item defaults independently of Bin existence, quantity or cost."""
    profile, _selected = _scope(pos_profile)
    if not isinstance(search, str) or len(search) > 140:
        frappe.throw(_("Search with up to 140 characters."))
    options = {}
    if search.strip():
        options["or_filters"] = {"name": ["like", "%" + search.strip() + "%"],
                                 "item_name": ["like", "%" + search.strip() + "%"]}
    # Apply native Item visibility before inspecting values. NULL defaults are
    # missing too; filtering in Python handles them consistently across sites.
    items = frappe.get_list("Item", filters={"is_stock_item": 1, "has_variants": 0},
        fields=["name", "item_name", "stock_uom", "valuation_rate", "disabled"],
        order_by="name asc", limit_page_length=0, **options)
    missing = [item for item in items if flt(item.get("valuation_rate")) <= 0]
    offset = max(0, cint(start))
    return {"items": missing[offset:offset + PAGE_SIZE], "has_more": len(missing) > offset + PAGE_SIZE,
            "page_size": PAGE_SIZE, "company": profile.company}


@frappe.whitelist()
def movements(pos_profile, item_code, warehouse, from_date=None, to_date=None, start=0):
    profile, _warehouses_selected = _scope(pos_profile, warehouse)
    _require(frappe.has_permission("Stock Ledger Entry", "read"))
    _stock_item(item_code, allow_disabled=True)
    begin, end = getdate(from_date or nowdate()), getdate(to_date or nowdate())
    if begin > end or (end - begin).days > 370:
        frappe.throw(_("Choose a movement period of up to one year."))
    rows = frappe.get_list("Stock Ledger Entry", filters={"item_code": item_code,
        "warehouse": warehouse, "company": profile.company, "is_cancelled": 0,
        "posting_date": ["between", [begin, end]]},
        fields=["name", "posting_date", "posting_time", "actual_qty", "qty_after_transaction",
                "valuation_rate", "stock_value", "stock_value_difference", "voucher_type", "voucher_no"],
        order_by="posting_date desc, posting_time desc, creation desc",
        limit_start=max(0, cint(start)), limit_page_length=PAGE_SIZE + 1)
    return {"rows": rows[:PAGE_SIZE], "has_more": len(rows) > PAGE_SIZE}


def _finite(value, positive=False):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        frappe.throw(_("Enter a finite valuation number."))
    if not math.isfinite(number) or (positive and number <= 0):
        frappe.throw(_("Enter a finite valuation greater than zero."))
    return number


def _proposed_rate(basis, amount, selling_price=None):
    if basis == "last_buying":
        return _proposed_rate("manual", selling_price)
    value = _finite(amount, positive=True)
    if basis == "manual":
        rate = flt(value, 6)
        if rate <= 0 or not math.isfinite(rate):
            frappe.throw(_("The valuation rounds to zero. Enter a higher rate."))
        return rate
    if basis != "selling_percentage" or value > 100:
        frappe.throw(_("Choose a selling-price percentage greater than zero and at most 100."))
    if selling_price is None or not math.isfinite(selling_price) or selling_price <= 0:
        frappe.throw(_("No valid stock-unit selling price or exchange rate is available."))
    rate = flt(selling_price * value / 100, 6)
    if rate <= 0 or not math.isfinite(rate):
        frappe.throw(_("The calculated valuation rounds to zero. Enter a higher rate."))
    return rate


def _snapshot(profile, code, warehouse, posting_date=None, posting_time=None):
    """Use the ledger, not Item defaults or a possibly stale Bin, for a correction."""
    _scope(profile.name, warehouse, write=True)
    item = _stock_item(code)
    if item.has_serial_no or item.has_batch_no:
        frappe.throw(_("Adjust serial or batch tracked items in ERPNext."))
    historical = posting_date is not None
    from frappe.utils import get_datetime
    when = get_datetime("{} {}".format(posting_date, posting_time)) if historical else now_datetime()
    if when > now_datetime():
        frappe.throw(_("The valuation correction cannot be in the future."))
    from erpnext.stock.utils import get_stock_balance
    qty, rate = get_stock_balance(code, warehouse, str(when.date()), str(when.time()), with_valuation_rate=True)
    ledger_filters = {"item_code": code, "warehouse": warehouse, "company": profile.company, "is_cancelled": 0}
    options = {}
    if historical:
        ledger_filters["posting_date"] = ["<=", str(when.date())]
        options["or_filters"] = [["posting_date", "<", str(when.date())], ["posting_time", "<=", str(when.time())]]
    latest = frappe.get_list("Stock Ledger Entry", filters=ledger_filters, fields=["name", "posting_date", "posting_time"],
        order_by="posting_date desc, posting_time desc, creation desc", limit_page_length=1, **options)
    if latest:
        # Future-dated stock must not be overwritten with a present-day balance.
        if get_datetime(str(latest[0].posting_date) + " " + str(latest[0].posting_time)) > when:
            frappe.throw(_("Future-dated stock exists. Review this item in ERPNext."))
    return {"item_code": code, "item_name": item.item_name, "stock_uom": item.stock_uom,
            "warehouse": warehouse, "qty": _finite(qty), "old_rate": _finite(rate),
            "ledger": latest[0].name if latest else None}


def _recovery_context(profile, rows, lock=False):
    """Anchor a forced correction before the pending sales of failed shifts.

    This is a historical valuation correction, never a present-day count with
    the unposted-sales check disabled. Unrelated rows are not backdated.
    """
    from frappe.utils import get_datetime
    from esafepos.api.stock_app import _unposted
    from esafepos.api.closing_repairs import _scope as failed_shift

    for row in rows:
        code, warehouse = row.get("item_code"), row.get("warehouse")
        if not isinstance(code, str) or not code or not isinstance(warehouse, str) or not warehouse:
            frappe.throw(_("Choose valid item and warehouse rows."))
        _scope(profile.name, warehouse, write=True)
        frappe.get_doc("Item", code).check_permission("read")
    held = _unposted(frappe._dict(items=rows))
    if not held:
        frappe.throw(_("No affected unposted sales remain. Use a current valuation adjustment instead."))
    names = sorted({name for row in held for name in row["invoices"]})
    shifts, moments = set(), []
    for name in names:
        invoice = frappe.get_doc("POS Invoice", name, for_update=lock)
        invoice.check_permission("read")
        permissions.assert_outlet(invoice.pos_profile)
        if (invoice.docstatus != 1 or invoice.get("consolidated_invoice")
                or not invoice.get("esafepos_session")
                or frappe.get_cached_value("POS Profile", invoice.pos_profile, "company") != profile.company):
            frappe.throw(_("The affected sales changed. Refresh and preview recovery again."))
        shifts.add(invoice.esafepos_session)
        moments.append(get_datetime("{} {}".format(invoice.posting_date, invoice.posting_time or "00:00:00")))
    for name in sorted(shifts):
        if lock:
            frappe.get_doc("POS Register Session", name, for_update=True).check_permission("read")
        # Includes an Open shift whose midnight/day posting failed. Ordinary
        # working shifts do not authorize historical recovery.
        failed_shift(name)
    when = min(moments) - timedelta(seconds=1)
    if when >= now_datetime():
        frappe.throw(_("The affected sales are future-dated. Review them in ERPNext."))
    return {"posting_date": str(when.date()), "posting_time": str(when.time()),
        "invoices": names, "shifts": sorted(shifts),
        "pairs": sorted([[r["item_code"], r["warehouse"]] for r in held])}


def _cache_key(preview_id):
    if not isinstance(preview_id, str) or len(preview_id) != 32 or any(c not in "0123456789abcdef" for c in preview_id):
        frappe.throw(_("This preview is invalid. Preview the adjustments again."))
    return "esafepos-inventory-valuation:" + frappe.session.user + ":" + preview_id


@frappe.whitelist(methods=["POST"])
def preview(pos_profile, rows=None, filters=None, basis="selling_percentage", amount=70, reason="", recover_closing=0):
    profile, _stores = _scope(pos_profile, write=True)
    from esafepos.api.stock_app import _has_workflow, _refuse_unposted, _unposted
    if _has_workflow("Stock Reconciliation"):
        frappe.throw(_("This site requires stock approval. Adjust valuations in ERPNext."))
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        frappe.throw(_("Enter an adjustment reason of 1 to 500 characters."))
    # Validate the formula even for empty selections.
    _proposed_rate(basis, amount, 1)
    if filters is not None:
        filters = frappe.parse_json(filters) if isinstance(filters, str) else filters
        if not isinstance(filters, dict) or set(filters) - {"warehouse", "search", "valuation", "stock"}:
            frappe.throw(_("Refresh the inventory filters."))
        _p, rows, more, _prices_unused, _stores = _rows(pos_profile, limit=MAX_ADJUSTMENTS, **filters)
        if more:
            frappe.throw(_("More than 100 rows match. Narrow the filters or select a page."))
    else:
        rows = frappe.parse_json(rows) if isinstance(rows, str) else rows
    if not isinstance(rows, list) or not rows or len(rows) > MAX_ADJUSTMENTS or any(not isinstance(r, dict) for r in rows):
        frappe.throw(_("Select between 1 and 100 item/warehouse rows."))
    if str(recover_closing) not in ("0", "1"):
        frappe.throw(_("Choose current valuation or failed-shift recovery."))
    recovery = _recovery_context(profile, rows) if cint(recover_closing) else None
    selected, skipped, seen, item_map = [], [], set(), {}
    for row in rows:
        code, warehouse = row.get("item_code"), row.get("warehouse")
        if not isinstance(code, str) or not isinstance(warehouse, str) or not code or not warehouse:
            frappe.throw(_("Choose valid item and warehouse rows."))
        if (code, warehouse) in seen:
            frappe.throw(_("Each item/warehouse may appear only once."))
        seen.add((code, warehouse))
        if recovery and [code, warehouse] not in recovery["pairs"]:
            skipped.append({"item_code": code, "warehouse": warehouse,
                            "reason": _("Not involved in the affected failed shifts; use a current adjustment.")})
            continue
        # Access denials always abort; never turn a denied scope into a skip.
        _scope(pos_profile, warehouse, write=True)
        item = frappe.get_doc("Item", code)
        item.check_permission("read")
        if item.disabled or not item.is_stock_item or item.has_variants or item.has_serial_no or item.has_batch_no:
            skipped.append({"item_code": code, "warehouse": warehouse, "reason": _("Disabled, non-stock, template or tracked item; review in ERPNext.")})
            continue
        snapshot = (_snapshot(profile, code, warehouse, recovery["posting_date"], recovery["posting_time"])
                    if recovery else _snapshot(profile, code, warehouse))
        if snapshot["qty"] <= 0:
            skipped.append({"item_code": code, "warehouse": warehouse, "reason": _("No positive ledger quantity to revalue.")})
            continue
        if not recovery and (abs(snapshot["qty"] - _finite(row.get("actual_qty"))) > 0.000001
                or abs(snapshot["old_rate"] - _finite(row.get("valuation_rate"))) > 0.000001):
            frappe.throw(_("Stock changed or the Bin differs from its ledger. Refresh and review before adjusting."))
        item_map[code] = item
        selected.append(snapshot)
    pricing = _prices(profile, item_map) if basis == "selling_percentage" else {}
    buying = _buying_rates(profile, item_map) if basis == "last_buying" else {}
    proposals = []
    for snapshot in selected:
        selling = pricing.get("prices", {}).get(snapshot["item_code"])
        buying_rate = buying.get("rates", {}).get(snapshot["item_code"])
        if basis == "last_buying" and buying_rate is None:
            skipped.append({"item_code": snapshot["item_code"], "warehouse": snapshot["warehouse"],
                "reason": _("No positive submitted buying rate in this company for the current stock unit.")})
            continue
        if basis == "selling_percentage" and selling is None:
            skipped.append({"item_code": snapshot["item_code"], "warehouse": snapshot["warehouse"],
                            "reason": _("No valid stock-unit selling price or exchange rate.")})
            continue
        rate = _proposed_rate(basis, amount, buying_rate if basis == "last_buying" else selling)
        if abs(rate - snapshot["old_rate"]) < 0.000001:
            skipped.append({"item_code": snapshot["item_code"], "warehouse": snapshot["warehouse"], "reason": _("Valuation is unchanged.")})
            continue
        snapshot.update({"new_rate": rate, "selling_price": selling,
            "buying_source": buying.get("sources", {}).get(snapshot["item_code"]),
            "old_value": flt(snapshot["qty"] * snapshot["old_rate"], 2),
            "new_value": flt(snapshot["qty"] * rate, 2),
            "difference": flt(snapshot["qty"] * (rate - snapshot["old_rate"]), 2)})
        if any(not math.isfinite(snapshot[field]) for field in ("old_value", "new_value", "difference")):
            frappe.throw(_("The resulting stock value is too large. Review this item in ERPNext."))
        proposals.append(snapshot)
    if proposals and not recovery:
        _refuse_unposted(_unposted(frappe._dict(items=proposals)))
    if pricing:
        # Only recheck prices actually used by submitted rows. Unchanged or
        # skipped rows must not make every mixed batch appear to have changed.
        codes = {row["item_code"] for row in proposals}
        pricing["prices"] = {code: price for code, price in pricing["prices"].items() if code in codes}
    if buying:
        codes = {row["item_code"] for row in proposals}
        buying["rates"] = {code: rate for code, rate in buying["rates"].items() if code in codes}
        buying["sources"] = {code: source for code, source in buying["sources"].items() if code in codes}
    token = uuid4().hex
    saved = {"user": frappe.session.user, "pos_profile": pos_profile, "company": profile.company,
        "basis": basis, "amount": None if basis == "last_buying" else _finite(amount), "reason": reason.strip(), "rows": proposals,
        "currency": frappe.get_cached_value("Company", profile.company, "default_currency"),
        "pricing": pricing, "buying": buying, "recovery": recovery}
    frappe.cache().set_value(_cache_key(token), saved, expires_in_sec=PREVIEW_TTL)
    return {"preview_id": token, "rows": proposals, "skipped": skipped, "currency": saved["currency"],
        "difference": flt(sum(r["difference"] for r in proposals), 2), "expires_in": PREVIEW_TTL,
        "recovery": recovery}


@frappe.whitelist(methods=["POST"])
def apply(preview_id):
    saved = frappe.cache().get_value(_cache_key(preview_id))
    if not saved or saved.get("user") != frappe.session.user or not saved.get("rows"):
        frappe.throw(_("The preview expired or has no changes. Preview the adjustments again."))
    profile, _stores = _scope(saved["pos_profile"], write=True)
    if profile.company != saved["company"]:
        frappe.throw(_("The register company changed. Preview the adjustments again."))
    from esafepos.api import register, audit
    from esafepos.api.stock_app import _has_workflow, _refuse_unposted, _unposted
    if _has_workflow("Stock Reconciliation"):
        frappe.throw(_("This site requires stock approval. Adjust valuations in ERPNext."))
    identity = hashlib.sha256((frappe.session.user + ":" + preview_id).encode()).hexdigest()[:32]
    name = "POS-VAL-" + identity
    marker = "EsafePOS inventory valuation " + identity
    lock = frappe.db.sql("select get_lock(%s, 0)", (register.CLOSING_LOCK,))
    if not lock or lock[0][0] != 1:
        frappe.throw(_("Closing or another valuation is running. Wait, then retry this preview."))
    try:
        # Locks and a deterministic document name make repeat requests safe.
        if frappe.db.get_value("Stock Reconciliation", name, "name", for_update=True):
            entry = frappe.get_doc("Stock Reconciliation", name, for_update=True)
            entry.check_permission("read")
            if entry.company != saved["company"] or entry.docstatus != 1 or not (entry.remarks or "").startswith(marker + "\n"):
                frappe.throw(_("Review the existing valuation entry in ERPNext."))
            return {"name": name, "docstatus": 1, "replayed": True}
        for code in sorted({r["item_code"] for r in saved["rows"]}):
            frappe.db.sql("select name from `tabItem` where name=%s for update", (code,))
        recovery = saved.get("recovery")
        if recovery:
            # Include every original affected pair even if its rate was
            # unchanged/skipped. A newly posted or edited sale invalidates it.
            recovery_rows = [{"item_code": p[0], "warehouse": p[1]} for p in recovery["pairs"]]
            if _recovery_context(profile, recovery_rows, lock=True) != recovery:
                frappe.throw(_("The affected shifts or sales changed. Preview recovery again."))
        item_map = {}
        for row in sorted(saved["rows"], key=lambda r: (r["item_code"], r["warehouse"])):
            frappe.db.sql("select name from `tabBin` where item_code=%s and warehouse=%s for update", (row["item_code"], row["warehouse"]))
            current = (_snapshot(profile, row["item_code"], row["warehouse"], recovery["posting_date"], recovery["posting_time"])
                       if recovery else _snapshot(profile, row["item_code"], row["warehouse"]))
            if (current["ledger"] != row["ledger"] or abs(current["qty"] - row["qty"]) > 0.000001
                    or abs(current["old_rate"] - row["old_rate"]) > 0.000001):
                frappe.throw(_("Stock or valuation changed after preview. Refresh and preview again."))
            _proposed_rate("manual", row["new_rate"])
            item_map[row["item_code"]] = frappe.get_doc("Item", row["item_code"])
        if saved["basis"] == "selling_percentage":
            pricing = _prices(profile, item_map)
            if pricing != saved["pricing"]:
                frappe.throw(_("Selling prices or the exchange rate changed. Preview again."))
        if saved["basis"] == "last_buying" and _buying_rates(profile, item_map) != saved.get("buying"):
            frappe.throw(_("The latest buying rate or its purchase document changed. Preview again."))
        when = now_datetime()
        entry = frappe.get_doc({"doctype": "Stock Reconciliation", "company": profile.company,
            "purpose": "Stock Reconciliation", "set_posting_time": 1,
            "posting_date": recovery["posting_date"] if recovery else str(when.date()),
            "posting_time": recovery["posting_time"] if recovery else str(when.time()),
            "remarks": marker + "\n" + saved["reason"],
            "items": [{"item_code": r["item_code"], "warehouse": r["warehouse"], "qty": r["qty"],
                       "valuation_rate": r["new_rate"]} for r in saved["rows"]]})
        entry.check_permission("create")
        entry.check_permission("submit")
        if not recovery:
            _refuse_unposted(_unposted(entry))
        entry.insert(set_name=name)
        entry.add_comment("Comment", json.dumps({"source": "Inventory dashboard", "reason": saved["reason"],
            "basis": saved["basis"], "amount": saved["amount"], "rows": saved["rows"],
            "failed_shift_recovery": recovery}, default=str))
        entry.submit()
        audit.log("Inventory valuation adjusted", pos_profile=profile.name,
            reference_doctype=entry.doctype, reference_name=entry.name,
            detail="{} warehouse rows. {}".format(len(saved["rows"]), saved["reason"]))
        # Persist before releasing the POS consolidation lock, as closing repairs do.
        frappe.db.commit()  # nosemgrep
        return {"name": entry.name, "docstatus": cint(entry.docstatus), "replayed": False}
    except Exception:
        frappe.db.rollback()
        raise
    finally:
        frappe.db.sql("select release_lock(%s)", (register.CLOSING_LOCK,))
