"""Permission-filtered projections shared by dashboard cards and expanded lists.

Child rows are read only after parents passed native permissions. Scan limits
fail explicitly rather than publishing misleading partial totals.
"""
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

PAGE = 20
SCAN_LIMIT = 50000


def _scan(doctype, filters, fields, or_filters=None):
    result = []
    while True:
        options = {"or_filters": or_filters} if or_filters else {}
        rows = frappe.get_list(doctype, filters=filters, fields=fields, order_by="name asc",
                               limit_start=len(result), limit_page_length=500, **options)
        result.extend(rows)
        if len(result) > SCAN_LIMIT:
            frappe.throw(_("Too many records. Narrow the dates, supplier, customer, or warehouse."))
        if len(rows) < 500:
            return result


def _fields(doctype, required, optional=()):
    meta = frappe.get_meta(doctype)
    return list(required) + [f for f in optional if meta.has_field(f)]


def _children(doctype, parents, fields):
    rows = []
    for i in range(0, len(parents), 500):
        rows.extend(frappe.get_all(doctype, filters={"parent": ["in", parents[i:i + 500]], "parenttype": doctype[:-5]},
                                  fields=fields, limit_page_length=SCAN_LIMIT + 1 - len(rows)))
        if len(rows) > SCAN_LIMIT:
            frappe.throw(_("Too many product lines. Narrow the reporting dates or search."))
    return rows


def _origin(row, doctype):
    if doctype == "POS Invoice" or row.get("is_consolidated") or row.get("pos_profile") or row.get("esafepos_b2b_profile") or row.get("esafepos_buying_profile") or row.get("esafepos_buying_key") or row.get("esafepos_session"):
        return "POS"
    if row.get("esafepos_invoice_origin") == "Customer Invoice":
        return "POS"
    return "ERP"


def _matches(row, ctx):
    state = row.get("status")
    wanted = ctx["status"]
    matches_status = (not wanted or state == wanted
                      or (wanted == "Awaiting clearance" and state in ("Received", "Deposited", "Clearance not recorded"))
                      or (wanted == "Returned / cancelled" and state in ("Returned", "Cancelled", "Bounced")))
    return ((ctx["source"] == "all" or row.get("source", "").lower() == ctx["source"])
            and (not ctx["search"] or ctx["search"] in " ".join(str(v or "") for v in row.values()).lower())
            and matches_status)


def _documents(ctx, doctype, party_field):
    if not frappe.has_permission(doctype, "read"):
        return []
    filters = {"company": ctx["company"], "docstatus": 1,
               "posting_date": ["between", [ctx["from_date"], ctx["to_date"]]]}
    if ctx["party"]:
        filters[party_field] = ctx["party"]
    profile_field = "esafepos_buying_profile" if doctype == "Purchase Invoice" else "pos_profile"
    alternatives = None
    if ctx["profile"]:
        if not frappe.get_meta(doctype).has_field(profile_field):
            return []
        if doctype == "Sales Invoice" and frappe.get_meta(doctype).has_field("esafepos_b2b_profile"):
            alternatives = {profile_field: ctx["profile"], "esafepos_b2b_profile": ctx["profile"]}
        else:
            filters[profile_field] = ctx["profile"]
    fields = _fields(doctype, ["name", "posting_date", party_field, "base_net_total", "base_grand_total", "is_return", "currency"],
                     ["status", "posting_time", "pos_profile", "esafepos_b2b_profile", "esafepos_buying_profile", "esafepos_buying_key", "esafepos_invoice_origin",
                      "is_consolidated", "consolidated_invoice", "base_discount_amount", "base_change_amount", "account_for_change_amount", "change_amount"])
    result = []
    for doc in _scan(doctype, filters, fields, alternatives):
        if doctype == "Sales Invoice" and cint(doc.get("is_consolidated")) and frappe.has_permission("POS Invoice", "read"):
            continue
        row = dict(doc, doctype=doctype, source=_origin(doc, doctype), date=str(doc.posting_date), document_currency=doc.currency, currency=ctx["currency"],
                   party=doc.get(party_field), amount=flt(doc.base_net_total), tax_inclusive=flt(doc.base_grand_total))
        if _matches(row, ctx):
            result.append(row)
    return result


def _panel(key, title, rows, columns=None, value=None, unit="money", tone="blue", note="", chart=False):
    return {"key": key, "title": title, "rows": rows,
            "series": _trend(rows) if key in ("sales", "purchases", "returns", "purchase_returns", "net_sales", "net_purchases", "profit") else [], "columns": columns or
            [["date", "Date"], ["name", "Document"], ["party", "Customer / supplier"], ["source", "Source"], ["status", "Status"], ["amount", "Net amount"], ["tax_inclusive", "Total including tax"]],
            "value": sum(flt(r.get("amount")) for r in rows) if value is None else value,
            "unit": unit, "tone": tone, "note": note, "chart": chart}


def _trend(rows, hourly=False):
    groups = defaultdict(float)
    for r in rows:
        key = "{:02d}:00".format(int(str(r.get("posting_time") or "0:00").split(":")[0])) if hourly else r["date"]
        groups[key] += flt(r.get("amount"))
    return [{"date": day, "amount": value} for day, value in sorted(groups.items())]


def _group(rows, field):
    groups = defaultdict(float)
    for r in rows:
        groups[r.get(field) or "Not recorded"] += flt(r.get("amount"))
    return [{"label": key, "amount": value} for key, value in sorted(groups.items(), key=lambda x: -x[1])]


def _sales(ctx):
    from esafepos.api import reports
    from esafepos.api.catalog import internal_item_codes
    document_ctx = dict(ctx, search="") if ctx.get("product_search") else ctx
    docs = _documents(document_ctx, "POS Invoice", "customer") + _documents(document_ctx, "Sales Invoice", "customer")
    sales = [r for r in docs if not cint(r.get("is_return"))]
    returns = [dict(r, amount=abs(r["amount"])) for r in docs if cint(r.get("is_return"))]
    invoices = [frappe._dict(dict(r, currency=r["document_currency"])) for r in docs]
    payments = [{"label": r["mode_of_payment"], "amount": r["amount"]} for r in reports._payments(invoices, ctx["company"])] if docs else []
    discounts = reports._line_discounts(invoices) if docs else {}
    discount_rows = [dict(r, amount=flt(discounts.get(r["name"])) + flt(r.get("base_discount_amount"))) for r in sales]
    discount_rows = [r for r in discount_rows if r["amount"]]
    lines, cost_lines = [], []
    internal = set(internal_item_codes())
    for doctype in ("POS Invoice", "Sales Invoice"):
        parents = {r["name"]: r for r in docs if r["doctype"] == doctype}
        for row in _children(doctype + " Item", list(parents), ["parent", "item_code", "item_name", "qty", "stock_qty", "stock_uom", "base_net_amount", "warehouse"]):
            if row.item_code in internal:
                continue
            if ctx["warehouse"] and row.warehouse != ctx["warehouse"]:
                continue
            if ctx.get("product_search") and ctx["search"] and ctx["search"] not in ((row.item_code or "") + " " + (row.item_name or "")).lower():
                continue
            parent = parents[row.parent]
            cost_lines.append(frappe._dict(dict(row, posted=parent.get("consolidated_invoice") if doctype == "POS Invoice" else parent["name"])))
            lines.append({"name": parent["name"], "date": parent["date"], "party": parent["party"],
                          "source": parent["source"], "item": row.item_code, "label": row.item_name or row.item_code,
                          "qty": flt(row.stock_qty), "uom": row.stock_uom, "warehouse": row.warehouse,
                          "amount": flt(row.base_net_amount)})
    qtycols = [["date", "Date"], ["item", "Product"], ["qty", "Quantity"], ["uom", "Unit"], ["name", "Invoice"], ["source", "Source"]]
    sold = [r for r in lines if r["qty"] > 0]
    returned = [dict(r, qty=abs(r["qty"])) for r in lines if r["qty"] < 0]
    units = defaultdict(float)
    for r in sold:
        units[r["uom"] or "units"] += r["qty"]
    quantities = ", ".join("{:g} {}".format(v, k) for k, v in sorted(units.items())) or "0"
    best = {}
    for line in sold:
        key = (line["item"], line["uom"])
        grouped = best.setdefault(key, dict(line, qty=0, amount=0))
        grouped["qty"] += line["qty"]
        grouped["amount"] += line["amount"]
    panels = [_panel("sales", "Sales", sales, note="Excluding tax · {} receipts".format(len(sales))),
              _panel("returns", "Returns", returns, tone="orange", note="{} return receipts".format(len(returns))),
              _panel("net_sales", "Net sales", docs, tone="teal", note="After returns · excluding tax"),
              _panel("items_sold", "Items sold", sold, qtycols, value=quantities, unit="text", note="Grouped by stock unit"),
              _panel("items_returned", "Items returned", returned, qtycols, value=len(returned), unit="count", note="Product lines returned"),
              _panel("discounts", "Discounts", discount_rows),
              _panel("sales_trend", "Sales trend", _trend(docs, ctx["from_date"] == ctx["to_date"]), [["date", "Hour / date"], ["amount", "Net sales"]], chart=True),
              _panel("payments", "Payment methods", payments, [["label", "Payment method"], ["amount", "Amount"]], note="Invoice tender after change; separate collections appear in Accounting"),
              _panel("best_sellers", "Best sellers", sorted(best.values(), key=lambda r: -r["amount"]),
                     [["label", "Product"], ["qty", "Quantity"], ["uom", "Unit"], ["amount", "Sales value"]])]
    if ctx["profit"]:
        reports._cost(cost_lines)
        cost_rows = []
        for ln, row in zip(cost_lines, lines):
            cost_rows.append(dict(row, cost=flt(ln.cost), profit=flt(row["amount"]) - flt(ln.cost),
                                  amount=flt(row["amount"]) - flt(ln.cost), status="Estimated" if ln.estimated else "Ledger-backed"))
        panels.append(_panel("profit", "Gross profit", cost_rows,
                             [["date", "Date"], ["item", "Product"], ["name", "Invoice"], ["cost", "Cost"], ["profit", "Gross profit"], ["status", "Cost basis"]],
                             tone="teal", note="{} lines use estimated cost; final ledger values can change after posting.".format(sum(1 for r in cost_rows if r["status"] == "Estimated"))))
    return panels


def _buying(ctx):
    docs = _documents(ctx, "Purchase Invoice", "supplier")
    sales = [r for r in docs if not cint(r.get("is_return"))]
    returns = [dict(r, amount=abs(r["amount"])) for r in docs if cint(r.get("is_return"))]
    return [_panel("purchases", "Purchases", sales, note="Excluding tax · {} invoices".format(len(sales))),
            _panel("purchase_returns", "Purchase returns", returns, tone="orange"),
            _panel("net_purchases", "Net purchases", docs, tone="teal", note="After returns · excluding tax"),
            _panel("purchase_trend", "Purchase trend", _trend(docs, ctx["from_date"] == ctx["to_date"]), [["date", "Hour / date"], ["amount", "Purchases"]], chart=True),
            _panel("suppliers", "Top suppliers", _group(docs, "party"), [["label", "Supplier"], ["amount", "Net purchases"]]),
            _panel("recent_purchases", "Recent purchases", sorted(docs, key=lambda r: (r["date"], r["name"]), reverse=True))]


def _cheques(ctx, direction):
    """A tracked customer cheque supersedes its linked clearance Payment Entry."""
    rows, linked = [], set()
    received = direction == "received"
    custom = "EsafePOS Customer Cheque"
    if received and frappe.has_permission(custom, "read"):
        filters = {"company": ctx["company"]}
        if ctx["profile"]:
            filters["pos_profile"] = ctx["profile"]
        if ctx["party"]:
            filters["customer"] = ctx["party"]
        for r in _scan(custom, filters, ["name", "customer", "amount", "currency", "status", "bank", "reference_no", "cheque_date",
                                        "received_date", "deposit_date", "clearance_date", "payment_entry", "pos_profile"]):
            if r.payment_entry:
                linked.add(r.payment_entry)
            rows.append(dict(r, party=r.customer, source="POS", doctype=custom, issued_date=None))
    if frappe.has_permission("Payment Entry", "read"):
        filters = {"company": ctx["company"], "docstatus": 1, "payment_type": "Receive" if received else "Pay",
                   "party_type": "Customer" if received else "Supplier"}
        if ctx["party"]:
            filters["party"] = ctx["party"]
        profile_field = "esafepos_b2b_profile" if received else "esafepos_buying_profile"
        can_link = not ctx["profile"] or frappe.get_meta("Payment Entry").has_field(profile_field)
        if ctx["profile"] and can_link:
            filters[profile_field] = ctx["profile"]
        fields = _fields("Payment Entry", ["name", "party", "posting_date", "mode_of_payment", "reference_no", "reference_date",
                                          "clearance_date", "base_paid_amount", "base_received_amount", "paid_from", "paid_to"],
                         ["esafepos_b2b_profile", "esafepos_buying_profile", "esafepos_supplier_payment_method"])
        modes = {r.name for r in frappe.get_all("Mode of Payment", filters={"type": "Bank"}, fields=["name"], limit_page_length=0)
                 if "cheque" in r.name.lower() or "check" in r.name.lower()}
        for r in _scan("Payment Entry", filters, fields) if can_link else []:
            if r.name in linked or not (r.get("esafepos_supplier_payment_method") == "Cheque" or r.mode_of_payment in modes):
                continue
            rows.append({"name": r.name, "doctype": "Payment Entry", "party": r.party,
                         "source": _origin(r, "Payment Entry"), "reference_no": r.reference_no,
                         "cheque_date": r.reference_date, "received_date": r.posting_date if received else None,
                         "issued_date": r.posting_date if not received else None, "deposit_date": None,
                         "clearance_date": r.clearance_date, "bank": r.paid_to if received else r.paid_from,
                         "status": "Cleared" if r.clearance_date else "Awaiting clearance",
                         "amount": flt(r.base_received_amount if received else r.base_paid_amount), "currency": ctx["currency"]})
    if received:
        # Include invoice cheque tenders as well as separate customer collections.
        invoices = []
        # Invoice dates must not constrain cheque-date filtering. Query all submitted
        # parents, then filter by the chosen cheque date below.
        for dt in ("POS Invoice", "Sales Invoice"):
            invoices.extend(_documents(dict(ctx, from_date="1900-01-01", to_date="9999-12-31", search="", status=""), dt, "customer"))
        for dt in ("POS Invoice", "Sales Invoice"):
            parents = {r["name"]: r for r in invoices if r["doctype"] == dt}
            for i in range(0, len(parents), 500):
                fields = _fields("Sales Invoice Payment", ["name", "parent", "mode_of_payment", "base_amount"], ["reference_no", "reference_date"])
                tenders = frappe.get_all("Sales Invoice Payment", filters={"parent": ["in", list(parents)[i:i + 500]], "parenttype": dt}, fields=fields, limit_page_length=0)
                for r in tenders:
                    if "cheque" not in (r.mode_of_payment or "").lower() and "check" not in (r.mode_of_payment or "").lower():
                        continue
                    parent = parents[r.parent]
                    rows.append({"name": r.name, "doctype": dt, "invoice": r.parent, "party": parent["party"], "source": parent["source"],
                                 "amount": flt(r.base_amount), "currency": ctx["currency"], "reference_no": r.get("reference_no"),
                                 "cheque_date": r.get("reference_date"), "received_date": parent["date"],
                                 "status": "Clearance not recorded", "bank": None})
    rows.extend(_journal_payments(ctx, direction, cheques_only=True))
    return _filter_cheques(rows, ctx)


def _journal_payments(ctx, direction, cheques_only=False):
    """Include native ERP journal receipts/payments and legacy POS collections."""
    if not frappe.has_permission("Journal Entry", "read"):
        return []
    received = direction == "received"
    filters = {"company": ctx["company"], "docstatus": 1}
    if not cheques_only:
        filters["posting_date"] = ["between", [ctx["from_date"], ctx["to_date"]]]
    fields = _fields("Journal Entry", ["name", "posting_date", "cheque_no", "cheque_date", "mode_of_payment"], ["esafepos_session", "clearance_date"])
    parents = {r.name: r for r in _scan("Journal Entry", filters, fields)}
    # Match a legacy POS journal to a register by its stored session, never owner.
    if ctx["profile"]:
        sessions = {r.name for r in _scan("POS Register Session", {"company": ctx["company"], "pos_profile": ctx["profile"]}, ["name"])} if frappe.has_permission("POS Register Session", "read") else set()
        parents = {k: r for k, r in parents.items() if r.get("esafepos_session") in sessions}
    accounts = []
    for i in range(0, len(parents), 500):
        accounts.extend(frappe.get_all("Journal Entry Account", filters={"parent": ["in", list(parents)[i:i + 500]], "parenttype": "Journal Entry"},
                                      fields=_fields("Journal Entry Account", ["parent", "account", "party_type", "party", "debit", "credit"], ["clearance_date"]), limit_page_length=0))
    grouped, clearance = {}, {}
    for a in accounts:
        if a.get("clearance_date"):
            clearance[a.parent] = a.clearance_date
        if a.party_type != ("Customer" if received else "Supplier") or not a.party or (ctx["party"] and a.party != ctx["party"]):
            continue
        key = (a.parent, a.party)
        amount = flt(a.credit) - flt(a.debit) if received else flt(a.debit) - flt(a.credit)
        grouped[key] = grouped.get(key, 0) + amount
    rows = []
    for (name, party), amount in grouped.items():
        r = parents[name]
        method = (r.mode_of_payment or "").lower()
        if amount <= 0 or (cheques_only and (not r.cheque_no or not ("cheque" in method or "check" in method))):
            continue
        # Only receipt/payment vouchers are collections, never sales accruals.
        if not cheques_only and not r.mode_of_payment:
            continue
        cleared = r.get("clearance_date") or clearance.get(name)
        row = dict(r, party=party, amount=amount, currency=ctx["currency"], date=str(r.posting_date), source=_origin(r, "Journal Entry"),
                   doctype="Journal Entry", reference_no=r.cheque_no, reference_date=r.cheque_date, bank=None,
                   received_date=r.posting_date if received else None, issued_date=r.posting_date if not received else None,
                   clearance_date=cleared, status="Cleared" if cleared else "Awaiting clearance")
        if _matches(row, ctx):
            rows.append(row)
    return rows


def _filter_cheques(rows, ctx):
    result = []
    for row in rows:
        date = row.get(ctx["date_type"])
        row["date"] = str(date)[:10] if date else None
        # Undated cheques remain visible and explicitly labelled.
        if date and not ctx["from_date"] <= str(date)[:10] <= ctx["to_date"]:
            continue
        if not _matches(row, ctx):
            continue
        today = nowdate()
        cheque_date = str(row.get("cheque_date") or "")[:10]
        if ctx["due"] and (not cheque_date or row.get("status") in ("Cleared", "Cancelled", "Returned", "Bounced")
                            or not {"today": cheque_date == today, "upcoming": cheque_date > today, "past": cheque_date < today}[ctx["due"]]):
            continue
        result.append(row)
    return sorted(result, key=lambda r: (r.get("date") or "9999", r["name"]))


def _cheque_panel(ctx, direction):
    rows = _cheques(ctx, direction)
    currencies = defaultdict(float)
    for r in rows:
        if r.get("status") not in ("Cancelled", "Returned", "Bounced"):
            currencies[r.get("currency") or ctx["currency"]] += flt(r["amount"])
    value = ", ".join("{} {:,.2f}".format(c, v) for c, v in sorted(currencies.items())) or "0"
    panel = _panel("cheques_" + direction, "Cheques received" if direction == "received" else "Cheques given", rows,
                  [["party", "Customer" if direction == "received" else "Supplier"], ["reference_no", "Cheque number"],
                   ["bank", "Bank / account"], ["amount", "Amount"], ["currency", "Currency"], ["cheque_date", "Cheque date"],
                   ["received_date" if direction == "received" else "issued_date", "Received date" if direction == "received" else "Issued date"],
                   ["deposit_date", "Deposit date"], ["clearance_date", "Cleared date"], ["status", "Status"], ["source", "Source"]],
                  value=value, unit="text", tone="orange", note="Cheque date is not clearance. Cancelled/returned cheques excluded from total. Missing dates remain listed.")
    totals = defaultdict(float)
    for r in rows:
        status = r.get("status")
        label = "Cleared" if status == "Cleared" else "Returned / cancelled" if status in ("Cancelled", "Returned", "Bounced") else "Awaiting clearance"
        totals[(label, r.get("currency") or ctx["currency"])] += flt(r["amount"])
    panel["cheque_totals"] = [{"label": k[0], "currency": k[1], "amount": v} for k, v in sorted(totals.items())]
    return panel


def _collections(ctx, direction):
    if not frappe.has_permission("Payment Entry", "read"):
        rows = _journal_payments(ctx, direction)
        return _panel("collections" if direction == "received" else "supplier_payments", "Customer collections" if direction == "received" else "Supplier payments", rows) if rows else None
    received = direction == "received"
    filters = {"company": ctx["company"], "docstatus": 1, "payment_type": "Receive" if received else "Pay",
               "party_type": "Customer" if received else "Supplier", "posting_date": ["between", [ctx["from_date"], ctx["to_date"]]]}
    if ctx["party"]:
        filters["party"] = ctx["party"]
    if ctx["profile"]:
        profile_field = "esafepos_b2b_profile" if received else "esafepos_buying_profile"
        if not frappe.get_meta("Payment Entry").has_field(profile_field):
            return None
        filters[profile_field] = ctx["profile"]
    fields = _fields("Payment Entry", ["name", "posting_date", "party", "mode_of_payment", "base_received_amount", "base_paid_amount", "reference_no", "reference_date", "clearance_date"], ["esafepos_b2b_profile", "esafepos_buying_profile", "esafepos_buying_key"])
    rows = [dict(r, date=str(r.posting_date), amount=flt(r.base_received_amount if received else r.base_paid_amount), source=_origin(r, "Payment Entry")) for r in _scan("Payment Entry", filters, fields)]
    rows = [r for r in rows if _matches(r, ctx)]
    rows.extend(_journal_payments(ctx, direction))
    return _panel("collections" if received else "supplier_payments", "Customer collections" if received else "Supplier payments", rows,
                  [["date", "Date"], ["party", "Customer" if received else "Supplier"], ["mode_of_payment", "Payment method"], ["reference_no", "Reference"], ["reference_date", "Reference date"], ["amount", "Amount"], ["source", "Source"]],
                  note="Separate posted Payment Entries, including cheques; do not add again to sales or purchase totals.")


def _balances(ctx, party_type):
    dt = "Sales Invoice" if party_type == "Customer" else "Purchase Invoice"
    if not frappe.has_permission(dt, "read"):
        return None
    filters = {"company": ctx["company"], "docstatus": 1, "outstanding_amount": ["!=", 0]}
    field = party_type.lower()
    if ctx["party"]:
        filters[field] = ctx["party"]
    profile_field = "pos_profile" if party_type == "Customer" else "esafepos_buying_profile"
    alternatives = None
    if ctx["profile"]:
        if not frappe.get_meta(dt).has_field(profile_field):
            return None
        if party_type == "Customer" and frappe.get_meta(dt).has_field("esafepos_b2b_profile"):
            alternatives = {profile_field: ctx["profile"], "esafepos_b2b_profile": ctx["profile"]}
        else:
            filters[profile_field] = ctx["profile"]
    rows = _scan(dt, filters, _fields(dt, ["name", "posting_date", "due_date", field, "outstanding_amount", "currency"],
                                    ["pos_profile", "esafepos_b2b_profile", "esafepos_buying_profile", "esafepos_buying_key", "esafepos_invoice_origin", "conversion_rate", "party_account_currency"]), alternatives)
    rows = [dict(r, party=r.get(field), date=str(r.posting_date), amount=flt(r.outstanding_amount) * (1 if r.get("party_account_currency") == ctx["currency"] else flt(r.get("conversion_rate") or 1)), currency=ctx["currency"], source=_origin(r, dt)) for r in rows]
    rows = [r for r in rows if _matches(r, ctx)]
    return _panel("receivable" if party_type == "Customer" else "payable", "Customers owe you" if party_type == "Customer" else "You owe suppliers", rows,
                  [["party", party_type], ["name", "Invoice"], ["date", "Invoice date"], ["due_date", "Due date"], ["amount", "Outstanding in company currency"], ["source", "Source"]],
                  note="Current outstanding invoices, including credit notes · not limited by reporting dates")


def _accounting(ctx):
    if ctx["profile"] or ctx["source"] != "all":
        return [], ["Cash/bank and general ledger cover the company. Select All POS + ERP at company level to view them."]
    if not frappe.has_permission("GL Entry", "read"):
        return [], ["Accounting balances require General Ledger read access."]
    filters = {"company": ctx["company"], "is_cancelled": 0, "posting_date": ["<=", max(nowdate(), ctx["to_date"])]}
    if ctx["party"]:
        filters["party"] = ctx["party"]
    if ctx.get("account"):
        filters["account"] = ctx["account"]
    entries = _scan("GL Entry", filters, _fields("GL Entry", ["name", "posting_date", "account", "party", "voucher_type", "voucher_no", "debit", "credit"], ["is_opening"]))
    entries = [dict(r, date=str(r.posting_date), amount=flt(r.debit) - flt(r.credit), source="ERP") for r in entries]
    account_info = {a.name: a for a in _scan("Account", {"company": ctx["company"], "is_group": 0}, ["name", "account_type", "root_type", "report_type"])} if frappe.has_permission("Account", "read") else {}
    accounts = {name: a.account_type for name, a in account_info.items()}
    panels = []
    ledger_columns = [["date", "Date"], ["account", "Account"], ["voucher_no", "Document"], ["party", "Customer / supplier"], ["debit", "Debit"], ["credit", "Credit"]]
    if frappe.has_permission("Account", "read"):
        for kind in ("Cash", "Bank"):
            selected = [r for r in entries if accounts.get(r["account"]) == kind and r["date"] <= nowdate()]
            detail = ctx.get("insight") == kind.lower()
            panels.append(_panel(kind.lower(), kind + " · posted balance", selected if detail else _group(selected, "account"), ledger_columns if detail else [["label", "Account"], ["amount", "Balance"]],
                                 note="Current posted balance; may include uncleared cheques. Review cheque lists separately."))
    period = [r for r in entries if ctx["from_date"] <= r["date"] <= ctx["to_date"] and _matches(r, ctx)]
    panels.extend(_profit_expenses(ctx, period, account_info, ledger_columns))
    panels.append(_panel("entries", "Posted accounting entries", sorted(period, key=lambda r: (r["date"], r["name"]), reverse=True),
                         [["date", "Date"], ["account", "Account"], ["voucher_no", "Document"], ["party", "Customer / supplier"], ["debit", "Debit"], ["credit", "Credit"]],
                         value=len(period), unit="count", note="Posted figures · open shifts may still be pending"))
    return panels, []


def _profit_expenses(ctx, entries, accounts, columns):
    """Signed posted P&L, excluding opening and period-closing transfers."""
    period = [r for r in entries if r.get("voucher_type") != "Period Closing Voucher" and r.get("is_opening") != "Yes"]
    income, costs, other = [], [], []
    for r in period:
        account = accounts.get(r["account"], {})
        if account.get("report_type") != "Profit and Loss":
            continue
        if account.get("root_type") == "Income":
            income.append(dict(r, amount=flt(r["credit"]) - flt(r["debit"])))
        elif account.get("root_type") == "Expense":
            target = costs if account.get("account_type") == "Cost of Goods Sold" else other
            target.append(dict(r, amount=flt(r["debit"]) - flt(r["credit"])))
    note = "Selected dates · posted ledger only; open shifts may be pending. Opening and period-closing transfers excluded."
    panels = [_panel("other_expenses", "Other expenses", other, columns, tone="orange", note=note + " Excludes cost of goods sold."),
              _panel("expense_breakdown", "Expenses by account", _group(costs + other, "account"), [["label", "Expense account"], ["amount", "Net expense"]], tone="orange", note=note)] if accounts else []
    if ctx["profit"] and accounts:
        # Expense rows are negative contributions in the expanded profit view.
        negative_costs = [dict(r, amount=-r["amount"]) for r in costs]
        negative_other = [dict(r, amount=-r["amount"]) for r in other]
        profit_columns = columns + [["amount", "Contribution to profit"]]
        panels.extend([_panel("income", "Income", income, columns, tone="teal", note=note),
                       _panel("cost_of_goods", "Cost of goods sold", costs, columns, note=note),
                       _panel("posted_gross_profit", "Gross profit · posted", income + negative_costs, profit_columns, tone="teal", note=note + " All income less cost of goods sold."),
                       _panel("net_profit", "Net profit · posted", income + negative_costs + negative_other, profit_columns, tone="teal", note=note + " Income minus all expenses; loss is negative.")])
    return panels


def _stock_selling_value(ctx, rows, items):
    columns = [["name", "Product"], ["label", "Product name"], ["warehouse", "Warehouse"], ["available", "Available now"],
               ["uom", "Stock unit"], ["selling_rate", "Selling price per stock unit"], ["amount", "Selling value"], ["status", "Price coverage"]]
    if not all(frappe.has_permission(dt, "read") for dt in ("Price List", "Item Price")):
        return _panel("stock_selling_value", "Stock selling value", [], columns, value="Not available", unit="text", note="Price List and Item Price read access are required.")
    lists = [r.name for r in _scan("Price List", {"enabled": 1, "selling": 1}, ["name"])]
    selected = ctx.get("price_list") or ""
    if selected and selected not in lists:
        frappe.throw(_("Choose an accessible selling price list."), frappe.PermissionError)
    if not selected:
        if ctx["profile"]:
            selected = frappe.get_cached_value("POS Profile", ctx["profile"], "selling_price_list")
        else:
            selected = frappe.db.get_single_value("Selling Settings", "selling_price_list")
        if selected not in lists:
            selected = lists[0] if len(lists) == 1 else ""
    priced, prices = [], {}
    if selected:
        from esafepos.api.inventory_dashboard import _prices
        profile = frappe._dict(company=ctx["company"], selling_price_list=selected)
        for offset in range(0, len(items), 500):
            info = _prices(profile, {item.name: item for item in items[offset:offset + 500]})
            prices.update(info["prices"])
    missing = 0
    for row in rows:
        if row["available"] <= 0:
            continue
        rate = prices.get(row["name"])
        missing += int(rate is None)
        priced.append(dict(row, selling_rate=rate, amount=row["available"] * rate if rate is not None else None,
                           status="Priced" if rate is not None else "Missing selling price / exchange rate"))
    note = "Live positive stock × today's generic stock-unit list price, in company currency. Before discounts and tax calculation; tax-inclusive lists retain included tax."
    if not selected:
        note = "Choose a selling price list to calculate the stock's selling value."
    elif missing:
        note += " {} of {} positions are unpriced and excluded; total is partial.".format(missing, len(priced))
    panel = _panel("stock_selling_value", "Stock selling value", priced, columns,
                   value=sum(flt(r["amount"]) for r in priced) if selected and (not priced or missing < len(priced)) else "Not available",
                   unit="money" if selected and (not priced or missing < len(priced)) else "text", tone="teal", note=note)
    panel.update(price_lists=lists, price_list=selected)
    return panel


def _stock(ctx):
    from esafepos.api.register import CLOSING_LOCK
    locked = frappe.db.sql("select get_lock(%s, 0)", (CLOSING_LOCK,))
    if not locked or locked[0][0] != 1:
        frappe.throw(_("Shift closing is updating stock. Refresh in a moment."))
    try:
        panels, warehouses = _stock_snapshot(ctx)
    finally:
        frappe.db.sql("select release_lock(%s)", (CLOSING_LOCK,))
    # Price/FX lookup may use ERPNext fallbacks; do not hold the closing lock
    # while pricing the already-consistent quantity snapshot.
    rows = next(p["rows"] for p in panels if p["key"] == "available")
    items = {r["name"]: frappe._dict(name=r["name"], stock_uom=r["uom"]) for r in rows}
    panels.append(_stock_selling_value(ctx, rows, list(items.values())))
    return panels, warehouses


def _stock_snapshot(ctx):
    warehouses = _scan("Warehouse", {"company": ctx["company"], "is_group": 0, "disabled": 0}, ["name"])
    allowed = [w.name for w in warehouses]
    if ctx["profile"]:
        profile = next(p for p in ctx["profiles"] if p.name == ctx["profile"])
        allowed = [profile.warehouse] if profile.warehouse in allowed else []
    if ctx["warehouse"]:
        if ctx["warehouse"] not in allowed:
            frappe.throw(_("You cannot view this warehouse."), frappe.PermissionError)
        allowed = [ctx["warehouse"]]
    items = _scan("Item", {"disabled": 0, "is_stock_item": 1, "has_variants": 0}, ["name", "item_name", "stock_uom"])
    items = [i for i in items if not ctx["search"] or ctx["search"] in (i.name + " " + (i.item_name or "")).lower()]
    if len(items) * len(allowed) > SCAN_LIMIT:
        frappe.throw(_("Select a warehouse or search for a product to view this stock catalogue."))
    bins = {}
    if allowed:
        # Internal Bin rows are constrained by permission-filtered Item/Warehouse sets.
        for i in range(0, len(items), 500):
            for b in frappe.get_all("Bin", filters={"warehouse": ["in", allowed], "item_code": ["in", [x.name for x in items[i:i + 500]]]},
                                    fields=["item_code", "warehouse", "actual_qty"] + (["stock_value", "valuation_rate"] if ctx["profit"] else []), limit_page_length=0):
                bins[(b.item_code, b.warehouse)] = b
    rows = []
    for wh in allowed:
        # Do not use the catalogue's fallback-to-empty: query failure must never
        # make pending sales look like available stock.
        from esafepos.api.catalog import _POS_HELD_SQL
        from esafepos import erpnext_compat
        pending = frappe.db.sql(_POS_HELD_SQL.format(sales_only="and pi.is_return = 0" if erpnext_compat.returns_held_until_posted() else ""), {"warehouse": wh}, as_dict=True)
        held = {r.item_code: flt(r.qty) for r in pending}
        for item in items:
            b = bins.get((item.name, wh), {})
            row = {"name": item.name, "label": item.item_name, "warehouse": wh, "uom": item.stock_uom,
                   "recorded": flt(b.get("actual_qty")), "pending": held.get(item.name, 0)}
            row["available"] = row["recorded"] - row["pending"]
            if ctx["profit"]:
                row.update(amount=flt(b.get("stock_value")), valuation_rate=flt(b.get("valuation_rate")))
            rows.append(row)
    columns = [["name", "Product code"], ["label", "Product"], ["warehouse", "Warehouse"], ["available", "Available now"],
               ["uom", "Unit"], ["recorded", "Recorded stock"], ["pending", "Awaiting shift closing"]]
    empty = [r for r in rows if r["available"] <= 0]
    reorder = {}
    for i in range(0, len(items), 500):
        for r in frappe.get_all("Item Reorder", filters={"parent": ["in", [x.name for x in items[i:i + 500]]], "warehouse": ["in", allowed or [""]]},
                                fields=["parent", "warehouse", "warehouse_reorder_level"], limit_page_length=0):
            reorder[(r.parent, r.warehouse)] = flt(r.warehouse_reorder_level)
    low = [r for r in rows if r["available"] > 0 and r["available"] <= reorder.get((r["name"], r["warehouse"]), 0)]
    panels = [_panel("available", "Stock available now", rows, columns, value=len([r for r in rows if r["available"] > 0]), unit="count", note="Product / warehouse positions · includes sales from open shifts"),
              _panel("out_of_stock", "Out of stock", empty, columns, value=len(empty), unit="count", tone="orange", note="Zero or negative live stock · includes products without stock records"),
              _panel("low_stock", "Low stock", low, columns, value=len(low), unit="count", tone="teal", note="Uses each product's warehouse reorder level")]
    if ctx["profit"]:
        panels.append(_panel("valuation", "Stock value", rows, columns + [["valuation_rate", "Valuation rate"], ["amount", "Posted stock value"]], note="Posted ERP valuation · open-shift quantities have not yet posted"))
    if frappe.has_permission("Stock Ledger Entry", "read") and allowed:
        ledger = _scan("Stock Ledger Entry", {"company": ctx["company"], "warehouse": ["in", allowed], "is_cancelled": 0,
                                              "posting_date": ["between", [ctx["from_date"], ctx["to_date"]]]},
                       ["name", "posting_date", "item_code", "warehouse", "actual_qty", "qty_after_transaction", "voucher_no"])
        codes = {i.name for i in items}
        units = {i.name: i.stock_uom for i in items}
        ledger = [dict(r, date=str(r.posting_date), uom=units.get(r.item_code)) for r in ledger if r.item_code in codes]
        panels.append(_panel("movements", "Posted stock movements", ledger,
                             [["date", "Date"], ["item_code", "Product"], ["warehouse", "Warehouse"], ["actual_qty", "Change"], ["uom", "Unit"], ["qty_after_transaction", "Recorded balance"], ["voucher_no", "Document"]],
                             value=len(ledger), unit="count", note="Posted ledger only; live availability above also includes open shifts"))
    return panels, allowed


def report(config, section, company, profile, start_date, end_date, source, party, warehouse, search, status, date_type, due, insight, start, account="", price_list=""):
    from esafepos.api.reports import _period
    if source not in ("all", "pos", "erp") or date_type not in ("cheque_date", "received_date", "issued_date", "clearance_date") or due not in ("", "today", "upcoming", "past"):
        frappe.throw(_("Choose valid report filters."))
    beginning, ending = _period(start_date, end_date)
    currency = frappe.get_cached_value("Company", company, "default_currency")
    ctx = {"company": company, "profile": profile, "profiles": config["profiles"], "from_date": str(beginning), "to_date": str(ending),
           "currency": currency, "profit": config["access"]["profit"], "source": source, "party": party,
           "warehouse": warehouse, "search": str(search or "").strip().lower(), "status": status, "date_type": date_type, "due": due}
    ctx["product_search"] = section == "stock" or insight in ("best_sellers", "items_sold", "items_returned", "profit")
    ctx.update(insight=insight, account=account, price_list=price_list)
    panels, notices, warehouses = [], [], []
    if section in ("quick", "selling") and not frappe.has_permission("POS Invoice", "read"):
        notices.append("Original daily till sales require POS Invoice read access. Consolidated ERP invoices are shown by their posting date instead.")
    def wanted(*keys):
        return not insight or insight in keys
    if section in ("quick", "selling") and config["access"]["selling"] and wanted("sales", "returns", "net_sales", "items_sold", "items_returned", "discounts", "sales_trend", "payments", "best_sellers", "profit"):
        panels.extend(_sales(ctx))
    if section == "buying" and wanted("purchases", "purchase_returns", "net_purchases", "purchase_trend", "suppliers", "recent_purchases"):
        panels.extend(_buying(ctx))
    if section in ("quick", "stock") and config["access"]["stock"] and wanted("available", "out_of_stock", "low_stock", "valuation", "movements", "stock_selling_value"):
        stock, warehouses = _stock(ctx)
        panels.extend(stock)
    if section == "stock" and config["access"]["selling"] and wanted("items_sold", "items_returned"):
        panels.extend(p for p in _sales(ctx) if p["key"] in ("items_sold", "items_returned"))
    if section in ("buying", "accounting"):
        payment = _collections(ctx, "given") if wanted("supplier_payments") else None
        if payment:
            panels.append(payment)
        p = _balances(ctx, "Supplier") if wanted("payable") else None
        if p:
            panels.append(p)
        if wanted("cheques_given") and (frappe.has_permission("Payment Entry", "read") or frappe.has_permission("Journal Entry", "read")):
            panels.append(_cheque_panel(ctx, "given"))
    if section in ("selling", "accounting"):
        payment = _collections(ctx, "received") if wanted("collections") else None
        if payment:
            panels.append(payment)
        p = _balances(ctx, "Customer") if wanted("receivable") else None
        if p:
            panels.append(p)
        if wanted("cheques_received") and any(frappe.has_permission(dt, "read") for dt in ("EsafePOS Customer Cheque", "Payment Entry", "Journal Entry", "POS Invoice", "Sales Invoice")):
            panels.append(_cheque_panel(ctx, "received"))
    if section == "accounting" and wanted("cash", "bank", "entries", "income", "cost_of_goods", "other_expenses", "expense_breakdown", "posted_gross_profit", "net_profit"):
        accounting, messages = _accounting(ctx)
        panels.extend(accounting)
        notices.extend(messages)
    if section in ("stock", "quick"):
        notices.append("Stock is current, regardless of reporting dates. POS / ERP filters apply to transactions, not shared stock balances.")
    parties = sorted({r["party"] for p in panels for r in p["rows"] if r.get("party")})
    statuses = sorted({r["status"] for p in panels for r in p["rows"] if r.get("status")})
    accounts = [r.name for r in _scan("Account", {"company": company, "is_group": 0}, ["name"])] if section == "accounting" and frappe.has_permission("Account", "read") else []
    price_panel = next((p for p in panels if p["key"] == "stock_selling_value"), {})
    price_meta = {"price_lists": price_panel.get("price_lists", []), "price_list": price_panel.get("price_list", "")}
    if insight:
        chosen = next((p for p in panels if p["key"] == insight), None)
        if not chosen:
            frappe.throw(_("This insight is unavailable for your current access."), frappe.PermissionError)
        offset = max(0, cint(start))
        rows = chosen.pop("rows")
        if not chosen["chart"] and not insight.startswith("cheques_") and insight != "best_sellers":
            rows = sorted(rows, key=lambda r: (str(r.get("date") or ""), str(r.get("name") or "")), reverse=True) if any(r.get("date") for r in rows) else rows
        chosen.update(rows=rows[offset:offset + PAGE], total=len(rows), start=offset, has_more=offset + PAGE < len(rows))
        return dict(price_meta, detail=chosen, currency=currency, notices=notices, warehouses=warehouses, parties=parties, statuses=statuses, accounts=accounts)
    for p in panels:
        rows = p["rows"]
        p["total"] = len(rows)
        p["rows"] = rows if p["chart"] else rows[:3]
    return dict(price_meta, panels=panels, currency=currency, from_date=str(beginning), to_date=str(ending), notices=notices, warehouses=warehouses, parties=parties, statuses=statuses, accounts=accounts)
