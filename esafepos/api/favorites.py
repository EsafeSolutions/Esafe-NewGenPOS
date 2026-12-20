"""Shared outlet favorites. Offline clients submit desired state and revision."""
import hashlib

import frappe

from esafepos.api.permissions import assert_outlet
from esafepos.outlets import outlet_of


def _outlet(pos_profile):
    assert_outlet(pos_profile)
    if not frappe.has_permission("Item", "read"):
        frappe.throw(frappe._("You cannot read products."), frappe.PermissionError)
    outlet = outlet_of(pos_profile)
    if not outlet:
        frappe.throw(frappe._("Choose an enabled register."))
    if not frappe.db.table_exists("POS Product Favorite"):
        frappe.throw(frappe._("Run site migration to enable shared store favorites."))
    return outlet["outlet"]


def _name(outlet, item_code):
    return hashlib.sha256((outlet + "\n" + item_code).encode("utf-8")).hexdigest()


def decide(current, desired, expected_revision):
    """Same desired state is an idempotent success, even after response loss."""
    if bool(current["active"]) == desired:
        return "unchanged"
    if int(current["revision"]) != expected_revision:
        return "conflict"
    return "update"


@frappe.whitelist()
def get_favorites(pos_profile):
    outlet = _outlet(pos_profile)
    rows = frappe.get_all("POS Product Favorite", filters={"outlet": outlet},
                          fields=["item_code", "active", "revision"], limit_page_length=0)
    codes = [row.item_code for row in rows]
    allowed = set(frappe.get_list("Item", filters={"name": ["in", codes or [""]],
                      "disabled": 0, "is_sales_item": 1, "has_variants": 0},
                      pluck="name", limit_page_length=0))
    return {"outlet": outlet, "states": [row for row in rows if row.item_code in allowed]}


@frappe.whitelist()
def get_favorite_items(pos_profile, item_codes):
    _outlet(pos_profile)
    codes = frappe.parse_json(item_codes) if isinstance(item_codes, str) else item_codes
    if not isinstance(codes, list) or len(codes) > 500 or any(not isinstance(code, str) for code in codes):
        frappe.throw(frappe._("Choose at most 500 product codes."))
    allowed = frappe.get_list("Item", filters={"name": ["in", codes or [""]],
                              "disabled": 0, "is_sales_item": 1, "has_variants": 0},
                              pluck="name", limit_page_length=500)
    from esafepos.api.catalog import get_items

    return get_items(pos_profile, item_codes=allowed, limit=500)


@frappe.whitelist()
def set_favorite(pos_profile, item_code, active, expected_revision=0):
    outlet = _outlet(pos_profile)
    from esafepos.api.catalog import get_items

    # Catalog rules include profile item groups, internal items and sale eligibility.
    item = frappe.get_doc("Item", item_code)
    item.check_permission("read")
    if not get_items(pos_profile, item_codes=[item_code])["items"]:
        frappe.throw(frappe._("This product is not available at this register."))
    if str(active) not in ("0", "1", "True", "False"):
        frappe.throw(frappe._("Invalid favorite state."))
    desired = str(active) in ("1", "True")
    expected = int(expected_revision)
    if expected < 0:
        frappe.throw(frappe._("Invalid favorite revision."))
    name = _name(outlet, item_code)
    # Serialize the first insert as well as updates. The profile's warehouse is
    # not the lock: several warehouses can share one named outlet.
    company = frappe.get_cached_value("POS Profile", pos_profile, "company")
    frappe.db.sql("select name from `tabCompany` where name=%s for update", (company,))
    locked = frappe.db.sql("select active, revision from `tabPOS Product Favorite` where name=%s for update",
                           (name,), as_dict=True)
    row = locked[0] if locked else None
    current = {"item_code": item_code, "active": int(row.active) if row else 0,
               "revision": int(row.revision) if row else 0}
    action = decide(current, desired, expected)
    if action != "update":
        return {"conflict": action == "conflict", "state": current, "outlet": outlet}
    current.update(active=int(desired), revision=current["revision"] + 1)
    if row:
        frappe.db.set_value("POS Product Favorite", name,
                            {"active": current["active"], "revision": current["revision"]})
    else:
        frappe.get_doc({"doctype": "POS Product Favorite", "name": name,
                        "outlet": outlet, **current}).insert(ignore_permissions=True)
    return {"conflict": False, "state": current, "outlet": outlet}
