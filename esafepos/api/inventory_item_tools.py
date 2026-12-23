"""Native buying Item Prices and outlet-scoped item promotions."""
import math

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from esafepos.api.inventory_dashboard import _scope
from esafepos.api.items import _can_edit_prices


def _item(pos_profile, item_code):
    profile, unused = _scope(pos_profile)
    item = frappe.get_doc("Item", item_code)
    item.check_permission("read")
    if item.has_variants:
        frappe.throw(_("Select an individual item or variant."))
    return profile, item


def _list(price_list):
    doc = frappe.get_doc("Price List", price_list)
    doc.check_permission("read")
    if not doc.enabled or not doc.buying or doc.selling:
        frappe.throw(_("Choose an enabled buying-only price list."))
    return doc


def _buying_price(item, price_list):
    rows = frappe.get_list("Item Price", filters={"item_code": item.name, "price_list": price_list,
        "buying": 1, "supplier": ["is", "not set"], "customer": ["is", "not set"],
        "batch_no": ["is", "not set"],
        "valid_upto": ["is", "not set"], "packing_unit": ["in", [0, 1]]},
        or_filters=[["uom", "=", item.stock_uom], ["uom", "is", "not set"]],
        fields=["name", "valid_from"], limit_page_length=501)
    if len(rows) > 500:
        frappe.throw(_("Review this item's buying price history in ERPNext."))
    today = getdate(nowdate())
    rows = [row for row in rows if not row.valid_from or getdate(row.valid_from) <= today]
    rows.sort(key=lambda row: getdate(row.valid_from) if row.valid_from else getdate("1900-01-01"), reverse=True)
    rows = [row for row in rows if (row.valid_from or "") == (rows[0].valid_from or "")] if rows else []
    if len(rows) > 1:
        frappe.throw(_("Multiple standing buying prices exist. Review Item Prices in ERPNext."))
    doc = frappe.get_doc("Item Price", rows[0].name) if rows else None
    if doc:
        doc.check_permission("read")
    return doc


def _simple_rule(doc, profile, item):
    rows = doc.get("items") or []
    return (doc.company == profile.company and doc.promotion_type == "Simple Discount"
            and not doc.apply_on_all and not doc.requires_coupon
            and doc.customer_eligibility == "All Customers" and not doc.get("customer_groups")
            and len(rows) == 1 and rows[0].applies_to == "Item" and rows[0].item_code == item.name
            and rows[0].role == "Buy" and len(doc.pos_profiles or []) == 1
            and doc.pos_profiles[0].pos_profile == profile.name)


@frappe.whitelist()
def commercial(pos_profile, item_code, price_list=""):
    profile, item = _item(pos_profile, item_code)
    can_read_prices = all(frappe.has_permission(dt, "read") for dt in ("Price List", "Item Price"))
    lists = frappe.get_list("Price List", filters={"enabled": 1, "buying": 1, "selling": 0},
                            fields=["name", "currency"], order_by="name asc", limit_page_length=0) if can_read_prices else []
    if price_list and price_list not in [row.name for row in lists]:
        frappe.throw(_("Choose an accessible buying price list."), frappe.PermissionError)
    selected = price_list or (lists[0].name if lists else "")
    price = _buying_price(item, selected) if selected else None
    rules = []
    if frappe.has_permission("POS Promotion", "read"):
        parents = frappe.get_all("POS Promotion Item", filters={"item_code": item.name, "applies_to": "Item"},
                                 pluck="parent", limit_page_length=501)
        if len(parents) > 500:
            frappe.throw(_("Use Settings Promotions to manage this item's rules."))
        names = frappe.get_list("POS Promotion", filters={"name": ["in", parents], "company": profile.company},
                               pluck="name", limit_page_length=500) if parents else []
        for name in names:
            doc = frappe.get_doc("POS Promotion", name)
            doc.check_permission("read")
            if _simple_rule(doc, profile, item):
                rules.append({"name": doc.name, "title": doc.title, "status": doc.status,
                              "discount_type": doc.discount_type, "discount_value": doc.discount_value,
                              "start_date": doc.start_date, "end_date": doc.end_date,
                              "modified": str(doc.modified), "can_edit": bool(doc.has_permission("write"))})
    return {"price_lists": lists, "price_list": selected, "rate": price.price_list_rate if price else None,
            "modified": str(price.modified) if price else "", "uom": item.stock_uom,
            "can_save_price": bool(_can_edit_prices() and (price.has_permission("write") if price else frappe.has_permission("Item Price", "create"))),
            "rules": rules, "can_create_discount": bool(frappe.has_permission("POS Promotion", "create"))}


@frappe.whitelist(methods=["POST"])
def save_buying_price(pos_profile, item_code, price_list, rate, expected_modified=""):
    unused, item = _item(pos_profile, item_code)
    if not _can_edit_prices() or not frappe.has_permission("Item Price", "read"):
        frappe.throw(_("Item price editing access is required."), frappe.PermissionError)
    selected = _list(price_list)
    try:
        value = float(rate)
    except (TypeError, ValueError):
        frappe.throw(_("Enter a non-negative buying price."))
    if not math.isfinite(value) or value < 0:
        frappe.throw(_("Enter a non-negative buying price."))
    doc = _buying_price(item, selected.name)
    if (str(doc.modified) if doc else "") != str(expected_modified or ""):
        frappe.throw(_("Buying price changed. Refresh before saving."))
    if doc:
        doc.check_permission("write")
        doc.price_list_rate = value
        doc.save()
    else:
        doc = frappe.get_doc({"doctype": "Item Price", "item_code": item.name, "uom": item.stock_uom,
                              "price_list": selected.name, "buying": 1, "selling": 0,
                              "currency": selected.currency, "price_list_rate": value})
        doc.check_permission("create")
        doc.insert()
    return {"name": doc.name, "modified": str(doc.modified)}


@frappe.whitelist(methods=["POST"])
def add_discount(pos_profile, item_code, title, discount_type, discount_value, start_date=None, end_date=None):
    profile, item = _item(pos_profile, item_code)
    if item.disabled:
        frappe.throw(_("Enable the item before adding a discount."))
    if not frappe.has_permission("POS Promotion", "create"):
        frappe.throw(_("Promotion creation access is required."), frappe.PermissionError)
    if discount_type not in ("Percentage", "Amount", "Fixed Price"):
        frappe.throw(_("Choose a supported discount type."))
    try:
        value = float(discount_value)
    except (TypeError, ValueError):
        frappe.throw(_("Enter a positive discount value."))
    if not math.isfinite(value) or value <= 0 or (discount_type == "Percentage" and value > 100):
        frappe.throw(_("Enter a positive discount value; percentage must not exceed 100."))
    if not isinstance(title, str) or not title.strip() or len(title) > 140:
        frappe.throw(_("Enter a discount title up to 140 characters."))
    doc = frappe.get_doc({"doctype": "POS Promotion", "title": title.strip(), "status": "Active",
        "promotion_type": "Simple Discount", "company": profile.company, "apply_on_all": 0,
        "requires_coupon": 0, "customer_eligibility": "All Customers", "price_basis": "Price Book Price",
        "stackable": 0, "priority": 0, "discount_type": discount_type, "discount_value": value,
        "start_date": start_date or None, "end_date": end_date or None,
        "monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1, "friday": 1, "saturday": 1, "sunday": 1,
        "pos_profiles": [{"pos_profile": profile.name}],
        "items": [{"applies_to": "Item", "item_code": item.name, "role": "Buy"}]})
    doc.check_permission("create")
    doc.insert()  # Existing POSPromotion date/offer validation and engine shape.
    return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def set_discount_status(pos_profile, item_code, name, status, expected_modified):
    profile, item = _item(pos_profile, item_code)
    doc = frappe.get_doc("POS Promotion", name)
    doc.check_permission("read")
    doc.check_permission("write")
    if not _simple_rule(doc, profile, item):
        frappe.throw(_("Manage this rule in Settings Promotions."), frappe.PermissionError)
    if status not in ("Active", "Inactive") or str(doc.modified) != str(expected_modified):
        frappe.throw(_("Refresh this discount before changing its status."))
    doc.status = status
    doc.save()
    return {"name": doc.name}
