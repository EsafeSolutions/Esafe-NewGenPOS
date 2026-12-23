"""Read-only, permission-scoped item checks for the mobile dashboard."""
import frappe
from frappe import _
from frappe.utils import flt

PAGE_SIZE = 20


def lookup(config, company=None, pos_profile=None, search="", warehouse="", price_list="", start=0, warehouse_scope=None):
    if not config["access"].get("stock"):
        frappe.throw(_("You cannot check items."), frappe.PermissionError)
    profile = None
    if pos_profile:
        profile = next((p for p in config["profiles"] if p.name == pos_profile), None)
        if not profile or (company and company != profile.company):
            frappe.throw(_("Choose an accessible register."), frappe.PermissionError)
        company = profile.company
    if company not in config["companies"]:
        frappe.throw(_("Choose an accessible company."), frappe.PermissionError)
    term = str(search or "").strip()
    try:
        offset = int(start)
    except (TypeError, ValueError):
        frappe.throw(_("Invalid item page."))
    if offset < 0 or offset > 50000 or len(term) > 140:
        frappe.throw(_("Invalid item search or page."))
    warehouses = [row.name for row in frappe.get_list("Warehouse", filters={"company": company, "disabled": 0, "is_group": 0},
                                                    fields=["name"], order_by="name asc", limit_page_length=0)]
    if warehouse_scope is not None:
        warehouses = [name for name in warehouses if name in warehouse_scope]
    elif profile:
        warehouses = [profile.warehouse] if profile.warehouse in warehouses else []
    if warehouse and warehouse not in warehouses:
        frappe.throw(_("Choose an accessible warehouse."), frappe.PermissionError)
    selected_warehouses = [warehouse] if warehouse else warehouses
    can_cost = bool(config["access"].get("profit") and frappe.has_permission("Bin", "read"))
    can_price = all(frappe.has_permission(dt, "read") for dt in ("Price List", "Item Price"))
    price_lists = [p.name for p in frappe.get_list("Price List", filters={"enabled": 1, "selling": 1}, fields=["name"],
                                                 order_by="name asc", limit_page_length=0)] if can_price else []
    if price_list and price_list not in price_lists:
        frappe.throw(_("Choose an accessible selling price list."), frappe.PermissionError)
    selected = price_list or (frappe.get_cached_value("POS Profile", pos_profile, "selling_price_list") if profile
                              else frappe.db.get_single_value("Selling Settings", "selling_price_list"))
    if selected not in price_lists:
        selected = price_lists[0] if len(price_lists) == 1 else ""
    result = {"items": [], "warehouses": warehouses, "price_lists": price_lists, "price_list": selected,
              "currency": frappe.get_cached_value("Company", company, "default_currency"), "can_see_cost": can_cost,
              "has_more": False, "next_start": offset,
              "note": "Current stock-unit prices in company currency. Cost is posted warehouse valuation, not the last buying rate. Available stock includes open-shift sales. Selling prices are before discounts and tax calculation; tax-inclusive lists retain included tax."}
    if not term:
        return result
    if len(term) < 2:
        frappe.throw(_("Enter at least two characters or scan a barcode."))
    barcodes = frappe.get_all("Item Barcode", filters={"barcode": term}, fields=["parent"], limit_page_length=51)
    if len(barcodes) > 50:
        frappe.throw(_("This barcode matches too many products. Search by item code."))
    matches = [["Item", "name", "like", "%" + term + "%"], ["Item", "item_name", "like", "%" + term + "%"]]
    if barcodes:
        matches.append(["Item", "name", "in", [b.parent for b in barcodes]])
    items = frappe.get_list("Item", filters={"disabled": 0, "has_variants": 0}, or_filters=matches,
                            fields=["name", "item_name", "stock_uom", "is_stock_item", "image"],
                            order_by="item_name asc, name asc", limit_start=offset, limit_page_length=PAGE_SIZE + 1)
    result["has_more"] = len(items) > PAGE_SIZE
    items = items[:PAGE_SIZE]
    result["next_start"] = offset + len(items)
    if not items:
        return result
    if len(items) * len(selected_warehouses) > 10000:
        frappe.throw(_("Choose a warehouse to narrow this item check."))
    from esafepos.api.register import CLOSING_LOCK
    from esafepos import erpnext_compat
    from esafepos.api.catalog import _POS_HELD_SQL
    locked = frappe.db.sql("select get_lock(%s, 0)", (CLOSING_LOCK,))
    if not locked or locked[0][0] != 1:
        frappe.throw(_("Shift closing is updating stock. Try again in a moment."))
    bins, pending = {}, {}
    try:
        codes = [i.name for i in items if i.is_stock_item]
        if codes and selected_warehouses:
            fields = ["item_code", "warehouse", "actual_qty"] + (["valuation_rate"] if can_cost else [])
            bins = {(r.item_code, r.warehouse): r for r in frappe.get_all("Bin", filters={"item_code": ["in", codes],
                    "warehouse": ["in", selected_warehouses]}, fields=fields, limit_page_length=0)}
            for wh in selected_warehouses:
                rows = frappe.db.sql(_POS_HELD_SQL.format(sales_only="and pi.is_return = 0" if erpnext_compat.returns_held_until_posted() else ""), {"warehouse": wh}, as_dict=True)
                pending[wh] = {r.item_code: flt(r.qty) for r in rows if r.item_code in codes}
    finally:
        frappe.db.sql("select release_lock(%s)", (CLOSING_LOCK,))
    prices = {}
    if selected and can_price:
        from esafepos.api.inventory_dashboard import _prices
        prices = _prices(frappe._dict(company=company, selling_price_list=selected), {i.name: i for i in items}, include_zero=True)["prices"]
    for item in items:
        positions = []
        for wh in selected_warehouses if item.is_stock_item else []:
            row = bins.get((item.name, wh))
            position = {"warehouse": wh, "available_qty": flt(row.get("actual_qty")) - pending.get(wh, {}).get(item.name, 0) if row else -pending.get(wh, {}).get(item.name, 0)}
            if can_cost:
                position["cost_rate"] = flt(row.valuation_rate) if row and row.get("valuation_rate") is not None else None
            positions.append(position)
        result["items"].append({"item_code": item.name, "item_name": item.item_name, "uom": item.stock_uom,
                                "image": item.image, "stock_item": bool(item.is_stock_item),
                                "selling_price": prices.get(item.name), "warehouses": positions})
    return result
