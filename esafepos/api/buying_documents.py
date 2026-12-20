"""Permission-scoped native buying documents and their real transaction connections."""
import hashlib
import importlib
import json
import math
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from esafepos.api import buying

KINDS = ("Material Request", "Request for Quotation", "Supplier Quotation", "Purchase Order",
         "Purchase Receipt", "Purchase Invoice", "Payment Entry", "Landed Cost Voucher", "Blanket Order")
STAGES = (("Request", ("Material Request",)), ("Enquiry", ("Request for Quotation",)),
          ("Quotation", ("Supplier Quotation",)), ("Order", ("Purchase Order", "Blanket Order")),
          ("Receive", ("Purchase Receipt",)), ("Invoice", ("Purchase Invoice",)),
          ("Settle", ("Payment Entry", "Journal Entry")))
MAPPERS = {
    ("Material Request", "Request for Quotation"): ("erpnext.stock.doctype.material_request.material_request", "make_request_for_quotation"),
    ("Material Request", "Purchase Order"): ("erpnext.stock.doctype.material_request.material_request", "make_purchase_order"),
    ("Request for Quotation", "Supplier Quotation"): ("erpnext.buying.doctype.request_for_quotation.request_for_quotation", "make_supplier_quotation_from_rfq"),
    ("Supplier Quotation", "Purchase Order"): ("erpnext.buying.doctype.supplier_quotation.supplier_quotation", "make_purchase_order"),
    ("Purchase Order", "Purchase Receipt"): ("erpnext.buying.doctype.purchase_order.purchase_order", "make_purchase_receipt"),
    ("Purchase Order", "Purchase Invoice"): ("erpnext.buying.doctype.purchase_order.purchase_order", "make_purchase_invoice"),
    ("Purchase Receipt", "Purchase Invoice"): ("erpnext.stock.doctype.purchase_receipt.purchase_receipt", "make_purchase_invoice"),
}
TYPES = {"Data", "Link", "Dynamic Link", "Select", "Check", "Int", "Float", "Currency", "Percent", "Date",
         "Datetime", "Time", "Small Text", "Text", "Long Text", "Text Editor", "Code", "Table"}
PROTECTED = {"company", "docstatus", "owner", "modified", "creation", "amended_from", "is_return", "return_against",
             "material_request_type", "blanket_order_type", "party_type", "workflow_state"}
SOURCES = {"material_request", "material_request_item", "request_for_quotation", "request_for_quotation_item", "supplier_quotation",
           "supplier_quotation_item", "purchase_order", "purchase_order_item", "po_detail", "purchase_receipt",
           "purchase_receipt_item", "pr_detail", "prevdoc_docname", "quotation_item", "against_blanket_order"}
DYNAMIC_TARGETS = {"Purchase Invoice", "Purchase Receipt", "Purchase Order", "Journal Entry", "Payment Entry"}
MAX_NODES = 60


def _kind(doctype, action="read"):
    if doctype not in KINDS or not frappe.db.exists("DocType", doctype):
        frappe.throw(_("This buying document type is unavailable."), frappe.PermissionError)
    buying._require(doctype, action)
    return frappe.get_meta(doctype)


def _scope(doc, profile):
    if doc.meta.has_field("company") and doc.get("company") != profile.company:
        frappe.throw(_("This document belongs to another company."), frappe.PermissionError)
    if doc.doctype == "Material Request" and doc.get("material_request_type") != "Purchase":
        frappe.throw(_("Only purchase material requests belong in Buying."), frappe.PermissionError)
    if doc.doctype == "Payment Entry" and doc.get("party_type") != "Supplier":
        frappe.throw(_("Only supplier payments belong in Buying."), frappe.PermissionError)
    if doc.doctype == "Blanket Order" and doc.get("blanket_order_type") != "Purchasing":
        frappe.throw(_("Only purchasing blanket orders belong in Buying."), frappe.PermissionError)
    supplier = doc.get("supplier") or (doc.get("party") if doc.get("party_type") == "Supplier" else None)
    if supplier:
        frappe.get_doc("Supplier", supplier).check_permission("read")


def _doc(profile, doctype, name, action="read"):
    _kind(doctype, action)
    doc = frappe.get_doc(doctype, name)
    doc.check_permission(action)
    _scope(doc, profile)
    return doc


def _permitted(meta, action="read", parent=None):
    return set(meta.get_permitted_fieldnames(parenttype=parent, permission_type=action))


def _fields(meta, parent=None, action="write"):
    readable = _permitted(meta, parent=parent)
    writable = _permitted(meta, action, parent)
    result = []
    for field in meta.fields:
        if (field.fieldname not in readable or field.fieldtype not in TYPES or field.get("hidden")
                or field.fieldname.startswith("esafepos_buying_") or field.fieldtype == "Code"):
            continue
        protected = field.fieldname in PROTECTED or field.fieldname in SOURCES or field.fieldname.startswith("esafepos_")
        row = {"name": field.fieldname, "label": _(field.label or field.fieldname), "type": field.fieldtype,
               "required": bool(field.get("reqd")), "readonly": bool(field.get("read_only") or protected or field.fieldname not in writable),
               "options": field.options or "", "default": field.get("default")}
        if field.fieldtype == "Table":
            child = frappe.get_meta(field.options)
            row["fields"] = [entry for entry in _fields(child, meta.name, action) if entry["type"] != "Table"]
        result.append(row)
    return result


def _row_key(doc):
    sources = {key: doc.get(key) for key in sorted(SOURCES) if doc.get(key)}
    if not sources:
        return doc.name if doc.name and not str(doc.name).startswith("new-") else None
    return hashlib.sha256(json.dumps(sources, sort_keys=True, default=str).encode()).hexdigest()


def _project(doc, fields):
    value = {"name": doc.name, "doctype": doc.doctype, "modified": doc.get("modified"), "docstatus": cint(doc.docstatus), "_row_key": _row_key(doc)}
    for field in fields:
        raw = doc.get(field["name"])
        value[field["name"]] = ([{**_project(row, field["fields"])} for row in raw or []]
                                      if field["type"] == "Table" else raw)
    return value


def _actions(doc):
    from esafepos.api.stock_app import _has_workflow
    workflow = bool(_has_workflow(doc.doctype))
    transitions = []
    if workflow and not doc.is_new():
        from frappe.model.workflow import get_transitions
        transitions = [row.get("action") for row in get_transitions(doc)]
    return {"write": doc.docstatus == 0 and frappe.has_permission(doc.doctype, "write", doc=doc),
            "submit": doc.docstatus == 0 and not workflow and bool(doc.meta.is_submittable) and frappe.has_permission(doc.doctype, "submit", doc=doc),
            "cancel": doc.docstatus == 1 and not workflow and frappe.has_permission(doc.doctype, "cancel", doc=doc),
            "amend": doc.docstatus == 2 and frappe.has_permission(doc.doctype, "amend", doc=doc) and frappe.has_permission(doc.doctype, "create"),
            "print": bool(frappe.has_permission(doc.doctype, "print", doc=doc)),
            "workflow": transitions,
            "next": [target for source, target in MAPPERS if source == doc.doctype and doc.docstatus == 1
                     and not doc.get("is_return") and frappe.has_permission(target, "read") and frappe.has_permission(target, "create")]}


def _pack(doc):
    fields = _fields(doc.meta, action="create" if doc.is_new() else "write")
    return {"document": _project(doc, fields), "fields": fields, "actions": _actions(doc)}


def _filters(meta, profile, supplier=None):
    filters = {"company": profile.company} if meta.has_field("company") else {}
    if meta.name == "Material Request":
        filters["material_request_type"] = "Purchase"
    if meta.name == "Payment Entry":
        filters["party_type"] = "Supplier"
    if meta.name == "Blanket Order":
        filters["blanket_order_type"] = "Purchasing"
    if supplier and meta.has_field("supplier"):
        filters["supplier"] = supplier
    elif supplier and meta.name == "Payment Entry":
        filters["party"] = supplier
    return filters


def _summary(doc):
    return {"doctype": doc.doctype, "name": doc.name, "docstatus": cint(doc.docstatus),
            "status": doc.get("status") or ("Cancelled" if doc.docstatus == 2 else "Submitted" if doc.docstatus == 1 else "Draft"),
            "date": doc.get("posting_date") or doc.get("transaction_date") or doc.get("creation"),
            "supplier": doc.get("supplier") or doc.get("party"), "currency": doc.get("currency") or doc.get("paid_from_account_currency"),
            "total": next((doc.get(name) for name in ("grand_total", "paid_amount", "total_taxes_and_charges", "total_amount") if doc.get(name) is not None), None),
            "outstanding": doc.get("outstanding_amount"), "received": doc.get("per_received"), "billed": doc.get("per_billed"),
            "is_return": doc.get("is_return"), "update_stock": doc.get("update_stock")}


@frappe.whitelist()
def catalogue(pos_profile):
    buying._context(pos_profile)
    kinds = []
    for name in KINDS:
        if frappe.db.exists("DocType", name) and frappe.has_permission(name, "read"):
            status_field = frappe.get_meta(name).get_field("status")
            statuses = [value for value in str(status_field.options or "").split("\n") if value] if status_field and status_field.fieldtype == "Select" else []
            kinds.append({"name": name, "create": frappe.has_permission(name, "create"), "statuses": statuses})
    extras = []
    for row in frappe.get_all("DocType", filters={"module": "Buying", "istable": 0}, fields=["name", "issingle"], limit_page_length=0):
        if row.name not in KINDS and frappe.has_permission(row.name, "read"):
            extras.append({"name": row.name, "single": bool(row.issingle),
                           "route": "/app/" + frappe.scrub(row.name).replace("_", "-")})
    for name in ("Subcontracting Order", "Subcontracting Receipt", "Purchase Taxes and Charges Template", "Item", "Item Price", "Price List", "Batch", "Serial No"):
        if name not in {row["name"] for row in extras} and frappe.db.exists("DocType", name) and frappe.has_permission(name, "read"):
            extras.append({"name": name, "single": False, "route": "/app/" + frappe.scrub(name).replace("_", "-")})
    reports = []
    if frappe.has_permission("Report", "read"):
        for row in frappe.get_list("Report", filters={"disabled": 0,
                "report_type": ["in", ["Query Report", "Script Report"]]}, or_filters={"module": "Buying", "ref_doctype": ["in", list(KINDS)]}, fields=["name", "ref_doctype"], limit_page_length=0):
            report = frappe.get_doc("Report", row.name)
            if report.is_permitted() and (not row.ref_doctype or frappe.has_permission(row.ref_doctype, "read")):
                reports.append({"name": row.name, "route": "/app/query-report/" + quote(row.name, safe="")})
    return {"kinds": kinds, "other_options": extras, "reports": reports, "stages": [label for label, names in STAGES], "today": nowdate()}


@frappe.whitelist()
def list_documents(pos_profile, doctype="Purchase Invoice", search="", supplier=None, status="", start=0, from_date=None, to_date=None):
    profile, currency = buying._context(pos_profile)
    meta = _kind(doctype)
    filters = _filters(meta, profile, supplier)
    if status in ("Draft", "Submitted", "Cancelled"):
        filters["docstatus"] = {"Draft": 0, "Submitted": 1, "Cancelled": 2}[status]
    elif status and meta.has_field("status"):
        filters["status"] = str(status)[:80]
    date_field = next((name for name in ("posting_date", "transaction_date") if meta.has_field(name)), "creation")
    if from_date and to_date:
        filters[date_field] = ["between", [buying._date(from_date, "from date"), buying._date(to_date, "to date")]]
    elif from_date:
        filters[date_field] = [">=", buying._date(from_date, "from date")]
    elif to_date:
        filters[date_field] = ["<=", buying._date(to_date, "to date")]
    readable = _permitted(meta) | {"name", "docstatus", "creation"}
    fields = ["name", "docstatus", "creation"] + [name for name in ("status", "posting_date", "transaction_date", "supplier", "party", "currency", "paid_from_account_currency", "grand_total", "paid_amount", "total_taxes_and_charges", "total_amount", "outstanding_amount", "per_received", "per_billed", "is_return", "update_stock") if meta.has_field(name) and name in readable]
    query = str(search or "").strip()[:100]
    rows = frappe.get_list(doctype, filters=filters, or_filters={name: ["like", "%" + query + "%"] for name in ("name", "supplier", "supplier_name", "bill_no") if name == "name" or (meta.has_field(name) and name in readable)} if query else None,
                           fields=fields, order_by=date_field + " desc, name desc", limit_start=max(0, cint(start)), limit_page_length=51)
    return {"rows": [_summary(frappe._dict(dict(row, doctype=doctype))) for row in rows[:50]], "has_more": len(rows) > 50, "currency": currency}


@frappe.whitelist()
def get_document(pos_profile, doctype, name):
    profile, currency = buying._context(pos_profile)
    return _pack(_doc(profile, doctype, name))


def _template(profile, currency, doctype, supplier=None, source=None):
    _kind(doctype, "create")
    if source:
        source = buying._rows([source], "source documents")[0]
        source_doc = _doc(profile, source.get("doctype"), source.get("name"))
        pair = (source_doc.doctype, doctype)
        if source.get("amend"):
            if source_doc.doctype != doctype or source_doc.docstatus != 2 or not frappe.has_permission(doctype, "amend", doc=source_doc):
                frappe.throw(_("Only a permitted cancelled document can be amended."), frappe.PermissionError)
            doc = frappe.copy_doc(source_doc)
            doc.name = None
            doc.docstatus = 0
            doc.amended_from = source_doc.name
        else:
            if pair not in MAPPERS or source_doc.docstatus != 1 or source_doc.get("is_return"):
                frappe.throw(_("Choose a submitted source with a supported next buying step."))
            module, method = MAPPERS[pair]
            target = frappe.new_doc(doctype)
            if supplier and target.meta.has_field("supplier"):
                buying._supplier(supplier)
                target.supplier = supplier
            if pair == ("Request for Quotation", "Supplier Quotation"):
                doc = getattr(importlib.import_module(module), method)(source_doc.name, target_doc=target, for_supplier=supplier)
            else:
                doc = getattr(importlib.import_module(module), method)(source_doc.name, target_doc=target)
    else:
        doc = frappe.new_doc(doctype)
    defaults = {"company": profile.company, "currency": currency, "conversion_rate": 1, "set_warehouse": profile.warehouse,
                "cost_center": profile.cost_center, "posting_date": nowdate(), "transaction_date": nowdate(),
                "schedule_date": nowdate(), "due_date": nowdate(), "party_type": "Supplier", "material_request_type": "Purchase",
                "blanket_order_type": "Purchasing"}
    if supplier:
        buying._supplier(supplier)
        defaults.update(supplier=supplier, party=supplier)
    for key, value in defaults.items():
        if doc.meta.has_field(key) and not doc.get(key):
            doc.set(key, value)
    if doc.meta.has_field("company"):
        doc.company = profile.company
    if doc.meta.has_field("esafepos_buying_profile"):
        doc.esafepos_buying_profile = profile.name
    _scope(doc, profile)
    return doc


@frappe.whitelist()
def document_template(pos_profile, doctype, supplier=None, source=None):
    profile, currency = buying._context(pos_profile)
    if isinstance(source, str):
        source = json.loads(source)
    return _pack(_template(profile, currency, doctype, supplier, source))


def _link(profile, doctype, name):
    if not name:
        return
    if doctype == "Company" and name != profile.company:
        frappe.throw(_("Choose this outlet's company."), frappe.PermissionError)
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")
    if doc.meta.has_field("company") and doc.get("company") and doc.company != profile.company:
        frappe.throw(_("Choose a linked document in this company."), frappe.PermissionError)


def _patch(profile, doc, payload, fields, child=False):
    if not isinstance(payload, dict):
        frappe.throw(_("Invalid document fields."))
    by_name = {row["name"]: row for row in fields}
    for name, raw in payload.items():
        if name in ("name", "doctype", "modified", "docstatus", "_row_key"):
            continue
        field = by_name.get(name)
        if not field:
            frappe.throw(_("An unavailable field was included: {0}.").format(name))
        if field["readonly"]:
            if field["type"] != "Table" and raw != doc.get(name) and str(raw or "") != str(doc.get(name) or ""):
                frappe.throw(_("This field cannot be changed: {0}.").format(field["label"]))
            continue
        if field["type"] == "Table":
            rows = buying._rows(raw, "document rows")
            originals = {row.name: row for row in doc.get(name) or []}
            by_key = {_row_key(row): row for row in doc.get(name) or [] if _row_key(row)}
            kept = []
            seen = set()
            used_rows = set()
            for values in rows:
                row_name = values.get("name")
                if row_name and row_name in seen:
                    frappe.throw(_("A document row cannot be repeated."))
                seen.add(row_name)
                row = originals.get(row_name) if row_name else None
                if row is None and values.get("_row_key"):
                    row = by_key.get(values["_row_key"])
                if row is None:
                    if row_name and not str(row_name).startswith("new-"):
                        frappe.throw(_("Reload the document before changing its rows."))
                    row = frappe.get_doc({"doctype": doc.meta.get_field(name).options})
                if id(row) in used_rows:
                    frappe.throw(_("A source row cannot be used twice."))
                used_rows.add(id(row))
                _patch(profile, row, values, field["fields"], child=True)
                kept.append(row)
            doc.set(name, kept)
        else:
            if field["type"] in ("Int", "Float", "Currency", "Percent") and raw not in (None, ""):
                try:
                    valid = math.isfinite(float(raw))
                except (ValueError, TypeError, OverflowError):
                    valid = False
                if not valid:
                    frappe.throw(_("Enter a finite number for {0}.").format(field["label"]))
            if field["type"] == "Link":
                _link(profile, field["options"], raw)
            if field["type"] == "Dynamic Link" and raw:
                target = payload.get(field["options"]) or doc.get(field["options"])
                if target not in DYNAMIC_TARGETS:
                    frappe.throw(_("Choose a supported buying reference."))
                _link(profile, target, raw)
            doc.set(name, raw)


def _identity(doctype, key, payload):
    meta = frappe.get_meta(doctype)
    if not all(meta.has_field(name) for name in ("esafepos_buying_last_key", "esafepos_buying_last_hash")):
        frappe.throw(_("Run the EsafePOS site migration before changing buying documents."))
    return buying._identity(doctype, key, payload)


def _previous(profile, doctype, identity, fingerprint):
    name = frappe.db.get_value(doctype, {"esafepos_buying_key": identity}, "name")
    if not name:
        return None
    doc = _doc(profile, doctype, name)
    if doc.get("esafepos_buying_hash") != fingerprint or doc.docstatus == 2:
        frappe.throw(_("This request was already used, or its document was cancelled."))
    return doc


@frappe.whitelist(methods=["POST"])
def save_document(pos_profile, doctype, values, idempotency_key, name=None, modified=None, supplier=None, source=None):
    profile, currency = buying._context(pos_profile)
    _kind(doctype, "write" if name else "create")
    values = json.loads(values) if isinstance(values, str) else values
    source = json.loads(source) if isinstance(source, str) else source
    identity, fingerprint = _identity(doctype, idempotency_key, {"profile": pos_profile, "name": name, "modified": modified, "values": values, "supplier": supplier, "source": source})
    # Shared company lock also serializes creation retries without a supplier yet.
    frappe.db.sql("select name from `tabCompany` where name=%s for update", (profile.company,))
    if not name:
        previous = _previous(profile, doctype, identity, fingerprint)
        if previous:
            return _pack(previous)
        doc = _template(profile, currency, doctype, supplier, source)
        doc.esafepos_buying_key, doc.esafepos_buying_hash = identity, fingerprint
    else:
        doc = _doc(profile, doctype, name, "write")
        if doc.get("esafepos_buying_last_key") == identity:
            if doc.get("esafepos_buying_last_hash") != fingerprint:
                frappe.throw(_("This request ID was used for different details."))
            return _pack(doc)
        if doc.docstatus != 0 or not modified or str(doc.modified) != str(modified):
            frappe.throw(_("This document changed or is no longer a draft. Reload before saving."))
    before_receipts = _receipts(doc)
    _patch(profile, doc, values, _fields(doc.meta, action="write" if name else "create"))
    _scope(doc, profile)
    if doc.get("update_stock") and any(row.get("purchase_receipt") for row in doc.get("items") or []):
        frappe.throw(_("These goods were received already. Turn off Update Stock to avoid receiving them twice."))
    _recalculate(doc, pull_receipts=bool(doc.doctype == "Landed Cost Voucher" and (_receipts(doc) != before_receipts or not doc.get("items"))))
    _scope(doc, profile)
    doc.esafepos_buying_last_key, doc.esafepos_buying_last_hash = identity, fingerprint
    if name:
        doc.save()
    else:
        doc.insert()
    _scope(doc, profile)
    return _pack(doc)


@frappe.whitelist(methods=["POST"])
def document_action(pos_profile, doctype, name, action, modified, idempotency_key):
    profile, currency = buying._context(pos_profile)
    doc = _doc(profile, doctype, name)
    identity, fingerprint = _identity(doctype, idempotency_key, {"profile": pos_profile, "name": name, "action": action, "modified": modified})
    frappe.db.sql("select name from `tabCompany` where name=%s for update", (profile.company,))
    doc.reload()
    _scope(doc, profile)
    if doc.get("esafepos_buying_last_key") == identity:
        if doc.get("esafepos_buying_last_hash") != fingerprint:
            frappe.throw(_("This request ID was used for different details."))
        return _pack(doc)
    if not modified or str(doc.modified) != str(modified):
        frappe.throw(_("This document changed. Reload before taking another action."))
    actions = _actions(doc)
    doc.esafepos_buying_last_key, doc.esafepos_buying_last_hash = identity, fingerprint
    if action == "Submit" and actions["submit"]:
        doc.submit()
    elif action == "Cancel" and actions["cancel"]:
        doc.cancel()
    elif action in actions["workflow"]:
        from frappe.model.workflow import apply_workflow
        doc = apply_workflow(doc, action)
    else:
        frappe.throw(_("This document action is not available."), frappe.PermissionError)
    return _pack(doc)


@frappe.whitelist()
def search_link(pos_profile, doctype, fieldname, search="", table=None, target_doctype=None):
    profile, currency = buying._context(pos_profile)
    meta = _kind(doctype)
    if table:
        parent_field = meta.get_field(table)
        if not parent_field or parent_field.fieldtype != "Table":
            frappe.throw(_("Choose a valid document table."))
        meta = frappe.get_meta(parent_field.options)
    fields = {row["name"]: row for row in _fields(meta, doctype if table else None)}
    field = fields.get(fieldname)
    if not field or field["type"] not in ("Link", "Dynamic Link"):
        frappe.throw(_("Choose a readable link field."), frappe.PermissionError)
    target = field["options"] if field["type"] == "Link" else target_doctype
    if field["type"] == "Dynamic Link" and target not in DYNAMIC_TARGETS:
        frappe.throw(_("Choose a supported buying reference."))
    buying._require(target, "read")
    target_meta = frappe.get_meta(target)
    filters = {"company": profile.company} if target_meta.has_field("company") else {}
    if target == "Company":
        filters["name"] = profile.company
    if target_meta.has_field("disabled"):
        filters["disabled"] = 0
    query = str(search or "").strip()[:100]
    permitted = _permitted(target_meta)
    title = next((name for name in ("item_name", "supplier_name", "account_name", "warehouse_name", "full_name")
                  if target_meta.has_field(name) and name in permitted), None)
    fields = ["name"] + ([title] if title else [])
    rows = frappe.get_list(target, filters=filters, or_filters={name: ["like", "%" + query + "%"] for name in fields} if query else None,
                           fields=fields, order_by="name", limit_page_length=20)
    return [{"name": row.name, "label": row.get(title) if title else row.name} for row in rows]



def _specs(doctype, allowed):
    meta = frappe.get_meta(doctype)
    permitted = _permitted(meta)
    specs = []
    for field in meta.fields:
        if field.fieldname not in permitted:
            continue
        if field.fieldtype == "Link" and field.options in allowed:
            specs.append((None, field.fieldname, field.options, None))
        if field.fieldtype == "Table":
            child = frappe.get_meta(field.options)
            child_read = _permitted(child, parent=doctype)
            for detail in child.fields:
                if detail.fieldname not in child_read:
                    continue
                if detail.fieldtype == "Link" and detail.options in allowed:
                    specs.append((field, detail.fieldname, detail.options, None))
                if detail.fieldtype == "Dynamic Link" and detail.options in child_read:
                    specs.append((field, detail.fieldname, None, detail.options))
    return specs


def _flow_doc(profile, doctype, name):
    if doctype == "Journal Entry":
        buying._require(doctype, "read")
        doc = frappe.get_doc(doctype, name)
        doc.check_permission("read")
        _scope(doc, profile)
        return doc
    return _doc(profile, doctype, name)


def _visible_summary(doc):
    permitted = _permitted(doc.meta) | {"name", "docstatus", "creation"}
    values = {key: doc.get(key) for key in permitted}
    return _summary(frappe._dict(dict(values, doctype=doc.doctype)))


@frappe.whitelist()
def document_flow(pos_profile, doctype, name):
    from esafepos.buying_flow import stages
    profile, currency = buying._context(pos_profile)
    root = _doc(profile, doctype, name)
    allowed = [kind for kind in KINDS + ("Journal Entry",) if frappe.db.exists("DocType", kind) and frappe.has_permission(kind, "read")]
    specs = {kind: _specs(kind, allowed) for kind in allowed}
    queue = [(root.doctype, root.name, 0)]
    visited, nodes, edges = set(), {}, set()
    budget = 140
    truncated = False
    while queue:
        kind, document_name, depth = queue.pop(0)
        key = kind + ":" + document_name
        if key in visited:
            continue
        if len(visited) >= MAX_NODES or budget <= 0:
            truncated = True
            break
        visited.add(key)
        try:
            doc = _flow_doc(profile, kind, document_name)
        except (frappe.PermissionError, frappe.DoesNotExistError):
            continue
        nodes[key] = dict(_visible_summary(doc), id=key)
        if depth >= 7:
            truncated = True
            continue
        for table, field, target, dynamic in specs[kind]:
            values = doc.get(table.fieldname) or [] if table else [doc]
            for row in values:
                destination = row.get(dynamic) if dynamic else target
                linked = row.get(field)
                if linked and destination in allowed:
                    upstream = destination + ":" + linked
                    edges.add((upstream, key, field))
                    queue.append((destination, linked, depth + 1))
        # Reverse references retain real child-row links, rather than matching suppliers/dates.
        for downstream in allowed:
            if budget <= 0:
                truncated = True
                break
            meta = frappe.get_meta(downstream)
            for table, field, target, dynamic in specs[downstream]:
                if target not in (None, kind):
                    continue
                if budget <= 0:
                    truncated = True
                    break
                base = _filters(meta, profile)
                filters = [[downstream, key_name, "=", value] for key_name, value in base.items()]
                owner = table.options if table else downstream
                filters.append([owner, field, "=", document_name])
                if dynamic:
                    filters.append([owner, dynamic, "=", kind])
                budget -= 1
                for found in frappe.get_list(downstream, filters=filters, fields=["name"], distinct=True, limit_page_length=MAX_NODES):
                    linked = downstream + ":" + found.name
                    edges.add((key, linked, field))
                    queue.append((downstream, found.name, depth + 1))
    connections = [{"from": source, "to": target, "field": field} for source, target, field in sorted(edges) if source in nodes and target in nodes and source != target]
    values = list(nodes.values())
    return dict(stages(values), nodes=values, connections=connections, truncated=truncated)



def _receipts(doc):
    return [(row.get("receipt_document_type"), row.get("receipt_document")) for row in doc.get("purchase_receipts") or []]


def _recalculate(doc, pull_receipts=False):
    if doc.doctype == "Landed Cost Voucher" and pull_receipts:
        doc.run_method("get_items_from_purchase_receipts")
    if callable(getattr(doc, "set_missing_values", None)):
        doc.run_method("set_missing_values")
    if callable(getattr(doc, "calculate_taxes_and_totals", None)):
        doc.run_method("calculate_taxes_and_totals")


@frappe.whitelist()
def preview_document(pos_profile, doctype, values, name=None, modified=None, supplier=None, source=None):
    profile, currency = buying._context(pos_profile)
    _kind(doctype, "write" if name else "create")
    values = json.loads(values) if isinstance(values, str) else values
    source = json.loads(source) if isinstance(source, str) else source
    doc = _doc(profile, doctype, name, "write") if name else _template(profile, currency, doctype, supplier, source)
    if doc.docstatus != 0 or (name and str(doc.modified) != str(modified)):
        frappe.throw(_("Reload the current draft before recalculating."))
    _patch(profile, doc, values, _fields(doc.meta, action="write" if name else "create"))
    _scope(doc, profile)
    _recalculate(doc, pull_receipts=bool(doctype == "Landed Cost Voucher"))
    _scope(doc, profile)
    return _pack(doc)
