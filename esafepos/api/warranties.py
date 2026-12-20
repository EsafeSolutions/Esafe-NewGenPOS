"""POS and B2B warranty entitlements and native Warranty Claim workflows."""
import hashlib
import json
from html import escape, unescape

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, nowdate, now_datetime, strip_html

from esafepos.api import permissions

SALE_TYPES = ("POS Invoice", "Sales Invoice")
STAGES = ("Received", "Diagnosing", "Awaiting supplier", "Repairing", "Ready for collection", "Closed", "Cancelled")
OUTCOMES = ("Repaired", "Replaced", "Refunded", "Rejected")


def _require(value):
    if not value:
        frappe.throw(_("Your account does not have access to this warranty action."), frappe.PermissionError)


def _reference(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 140:
        frappe.throw(_("Choose a valid record reference."))
    return value.strip()


def _context(pos_profile):
    pos_profile = _reference(pos_profile)
    permissions.assert_outlet(pos_profile)
    profile = frappe.get_doc("POS Profile", pos_profile)
    profile.check_permission("read")
    _require(frappe.has_permission("Warranty Claim", "read"))
    if not frappe.get_meta("Warranty Claim").has_field("esafepos_request_key"):
        frappe.throw(_("Run the site migration before using warranties."))
    return profile


def can_manage(action="create"):
    return bool(permissions.allowed(permissions.WARRANTY) and frappe.has_permission("Warranty Claim", action)
                and not frappe.db.exists("Workflow", {"document_type": "Warranty Claim", "is_active": 1}))


def _source(profile, doctype, name, allow_return=False, require_submitted=True):
    _require(doctype in SALE_TYPES)
    name = _reference(name)
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")
    _require(doc.company == profile.company)
    if (require_submitted and doc.docstatus != 1) or (doc.get("is_return") and not allow_return):
        frappe.throw(_("Choose a submitted customer sale."))
    origin = doc.get("esafepos_b2b_profile") or doc.get("pos_profile")
    if origin:
        permissions.assert_outlet(origin)
    frappe.get_doc("Customer", doc.customer).check_permission("read")
    return doc


def row_serials(row):
    values = {value.strip() for value in str(row.get("serial_no") or "").splitlines() if value.strip()}
    if row.get("serial_and_batch_bundle"):
        bundle = frappe.get_doc("Serial and Batch Bundle", row.serial_and_batch_bundle)
        values.update(entry.serial_no for entry in bundle.entries if entry.serial_no)
    if not values and row.get("delivery_note") and row.get("dn_detail"):
        delivery = frappe.get_doc("Delivery Note", row.delivery_note)
        original = next((entry for entry in delivery.items if entry.name == row.dn_detail and entry.item_code == row.item_code), None)
        if original:
            values.update(row_serials(original))
    return values


def _days(value):
    try:
        days = int(value)
        valid = float(value) == days and 0 <= days <= 36500
    except (ValueError, TypeError, OverflowError):
        valid = False
    if not valid:
        frappe.throw(_("Enter a whole warranty duration between 0 and 36500 days."))
    return days


def item_days(item):
    # Keep the existing POS custom field and ERPNext's standard period aligned.
    from esafepos.api.catalog import warranty_field
    field = warranty_field()
    return cint(item.get(field)) if field else 0


def snapshot_sale(doc, method=None):
    if doc.get("is_return"):
        return
    for row in doc.get("items") or []:
        if not frappe.get_meta(row.doctype).has_field("esafepos_warranty_recorded"):
            continue
        item = frappe.get_cached_doc("Item", row.item_code)
        days = item_days(item)
        start = doc.get("posting_date") or nowdate()
        terms = item.get("esafepos_warranty_terms") or ""
        source_type, source_name, source_row = None, None, None
        if row.get("pos_invoice") and row.get("pos_invoice_item"):
            source_type, source_name, source_row = "POS Invoice", row.pos_invoice, row.pos_invoice_item
        elif row.get("delivery_note") and row.get("dn_detail"):
            source_type, source_name, source_row = "Delivery Note", row.delivery_note, row.dn_detail
        if source_name:
            delivery = frappe.get_doc(source_type, source_name)
            original = next((entry for entry in delivery.items if entry.name == source_row), None)
            if (delivery.docstatus == 1 and delivery.company == doc.company and original
                    and original.item_code == row.item_code and original.get("esafepos_warranty_recorded")):
                days, start, terms = original.esafepos_warranty_days, original.esafepos_warranty_start_date, original.esafepos_warranty_terms
        row.esafepos_warranty_recorded = 1
        row.esafepos_warranty_days = days
        row.esafepos_warranty_start_date = start
        row.esafepos_warranty_end_date = add_days(start, days) if days else None
        row.esafepos_warranty_terms = terms


def sync_serial_warranty(doc, method=None):
    """Keep the native serial view consistent after posting and consolidation."""
    if doc.get("is_return"):
        return
    for row in doc.get("items") or []:
        if not row.get("esafepos_warranty_recorded"):
            continue
        for value in row_serials(row):
            frappe.db.set_value("Serial No", value, {
                "warranty_period": cint(row.get("esafepos_warranty_days")),
                "warranty_expiry_date": row.get("esafepos_warranty_end_date"),
            }, update_modified=False)


def capture_supplier_warranty(doc, method=None):
    if doc.get("is_return"):
        return
    if doc.doctype == "Purchase Invoice" and not doc.get("update_stock"):
        return
    if doc.doctype == "Stock Entry" and doc.get("purpose") != "Material Receipt":
        return
    for row in doc.get("items") or []:
        item = frappe.get_cached_doc("Item", row.item_code)
        if not item.has_serial_no or row.qty <= 0:
            continue
        for value in row_serials(row):
            serial = frappe.get_doc("Serial No", value)
            if not frappe.get_meta("Serial No").has_field("esafepos_supplier_warranty_recorded"):
                continue
            if serial.get("esafepos_supplier_warranty_recorded"):
                continue
            days = cint(row.get("esafepos_supplier_warranty_days") if row.get("esafepos_supplier_warranty_override") else item.get("esafepos_supplier_warranty_days"))
            start = doc.get("posting_date") or nowdate()
            frappe.db.set_value("Serial No", value, {
                "esafepos_supplier_warranty_recorded": 1, "esafepos_supplier_warranty_days": days,
                "esafepos_supplier_warranty_start": start,
                "esafepos_supplier_warranty_end": add_days(start, days) if days else None,
                "esafepos_warranty_supplier": doc.get("supplier"),
            }, update_modified=False)


def _returned(doc, serial_no):
    sources = [(doc.doctype, doc.name)]
    if doc.doctype == "POS Invoice" and doc.get("consolidated_invoice"):
        sources.append(("Sales Invoice", doc.consolidated_invoice))
    for kind, source in sources:
        names = frappe.get_all(kind, filters={"return_against": source, "is_return": 1, "docstatus": 1}, pluck="name")
        for name in names:
            returned = frappe.get_doc(kind, name)
            if any(serial_no in row_serials(row) for row in returned.items):
                return True
    return False


def _entitlement(doc, row, serial_no):
    if row.get("pos_invoice"):
        frappe.throw(_("Use the original POS invoice for warranty service, not its consolidated invoice."))
    if serial_no not in row_serials(row):
        frappe.throw(_("This serial number was not sold on the selected invoice row."))
    serial = frappe.get_doc("Serial No", serial_no)
    serial.check_permission("read")
    if serial.item_code != row.item_code:
        frappe.throw(_("Serial and sale item do not match."))
    recorded = bool(row.get("esafepos_warranty_recorded"))
    item = frappe.get_cached_doc("Item", row.item_code)
    item.check_permission("read")
    days = cint(row.get("esafepos_warranty_days")) if recorded else item_days(item)
    start = row.get("esafepos_warranty_start_date") if recorded else doc.posting_date
    end = row.get("esafepos_warranty_end_date") if recorded else add_days(start, days) if days else None
    returned = _returned(doc, serial_no)
    covered = bool(end and getdate(start) <= getdate(nowdate()) <= getdate(end) and not returned)
    supplier = serial.get("esafepos_warranty_supplier")
    supplier_visible = not supplier or bool(frappe.has_permission("Supplier", "read", doc=supplier))
    return {"source_type": doc.doctype, "source_name": doc.name, "source_row": row.name,
        "item_code": row.item_code, "item_name": row.item_name, "serial_no": serial_no,
        "customer": doc.customer, "customer_name": doc.get("customer_name") or doc.customer,
        "start_date": str(start), "end_date": str(end) if end else None, "warranty_days": days,
        "terms": row.get("esafepos_warranty_terms") if recorded else item.get("esafepos_warranty_terms"),
        "covered": covered, "returned": returned, "historical_estimate": not recorded,
        "supplier": supplier if supplier_visible else None,
        "supplier_start": serial.get("esafepos_supplier_warranty_start") if supplier_visible else None,
        "supplier_end": serial.get("esafepos_supplier_warranty_end") if supplier_visible else None,
        "supplier_covered": bool(supplier_visible and serial.get("esafepos_supplier_warranty_end") and
            getdate(nowdate()) <= getdate(serial.esafepos_supplier_warranty_end))}


@frappe.whitelist()
def get_context(pos_profile):
    profile = _context(pos_profile)
    return {"company": profile.company, "today": nowdate(), "can_create": bool(can_manage()),
        "can_update": bool(can_manage("write")), "can_configure": bool(frappe.has_permission("Item", "write")),
        "stages": STAGES, "outcomes": OUTCOMES, "replacement_policy": "New warranty from replacement sale date"}


@frappe.whitelist()
def lookup(pos_profile, query, customer=None):
    profile = _context(pos_profile)
    query = str(query or "").strip()
    if not query or len(query) > 140:
        frappe.throw(_("Enter a serial number or exact invoice number."))
    if customer:
        frappe.get_doc("Customer", customer).check_permission("read")
    results = []
    truncated = False
    for kind in SALE_TYPES:
        if not frappe.has_permission(kind, "read"):
            continue
        filters = {"company": profile.company, "docstatus": 1, "is_return": 0}
        if customer:
            filters["customer"] = customer
        exact = frappe.get_list(kind, filters=dict(filters, name=query), pluck="name", limit_page_length=1)
        if exact:
            names = exact
        elif frappe.db.exists("Serial No", query):
            # Permission-filtered candidates via child fields, then exact serial matching.
            serial_filters = [[kind, key, "=", value] for key, value in filters.items()]
            serial_filters.append([kind + " Item", "serial_no", "like", "%" + query + "%"])
            names = frappe.get_list(kind, filters=serial_filters, pluck="name", order_by="posting_date desc", limit_page_length=51)
            # Bundle-only historical rows need the native serial transaction references.
            if frappe.db.exists("DocType", "Serial and Batch Entry"):
                bundle_names = frappe.get_all("Serial and Batch Entry", filters={"serial_no": query}, pluck="parent")
                if bundle_names:
                    native = frappe.get_all("Serial and Batch Bundle", filters={"name": ["in", bundle_names], "voucher_type": kind}, pluck="voucher_no")
                    if native:
                        names += frappe.get_list(kind, filters=dict(filters, name=["in", native]), pluck="name", limit_page_length=51)
        else:
            names = []
        truncated = truncated or len(names) > 50
        for name in list(dict.fromkeys(names))[:50]:
            doc = _source(profile, kind, name)
            for row in doc.items:
                if row.get("pos_invoice"):
                    continue
                for serial_no in sorted(row_serials(row)):
                    if not exact and serial_no != query:
                        continue
                    results.append(_entitlement(doc, row, serial_no))
                    if len(results) >= 100:
                        return {"items": results, "truncated": True}
    return {"items": results, "truncated": truncated}


def _identity(key, values):
    if not isinstance(key, str) or not 16 <= len(key) <= 140:
        frappe.throw(_("A valid warranty retry identity is required."))
    identity = hashlib.sha256((frappe.session.user + ":" + key).encode()).hexdigest()
    fingerprint = hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()
    return identity, fingerprint


def _claim(profile, name, write=False):
    name = _reference(name)
    if write:
        frappe.db.sql("select name from `tabWarranty Claim` where name=%s for update", (name,))
    doc = frappe.get_doc("Warranty Claim", name)
    doc.check_permission("write" if write else "read")
    _require(doc.company == profile.company and doc.get("esafepos_profile") == profile.name)
    _source(profile, doc.esafepos_source_type, doc.esafepos_source_name, require_submitted=write)
    return doc


def _serialize(doc):
    keys = ("name", "modified", "customer", "item_code", "item_name", "serial_no", "status", "complaint_date",
            "warranty_expiry_date", "esafepos_warranty_start", "esafepos_warranty_estimated", "esafepos_source_type", "esafepos_source_name",
            "esafepos_source_row", "esafepos_service_stage", "esafepos_outcome", "esafepos_supplier",
            "esafepos_supplier_start", "esafepos_supplier_end", "esafepos_supplier_reference", "esafepos_return_type",
            "esafepos_return_name", "esafepos_replacement_type", "esafepos_replacement_name", "esafepos_replacement_serial",
            "esafepos_replacement_policy", "resolution_date", "resolved_by")
    result = {key: doc.get(key) for key in keys}
    result.update(complaint=unescape(strip_html(doc.get("complaint") or "")), resolution_details=doc.get("resolution_details") or "")
    if result["esafepos_supplier"] and not frappe.has_permission("Supplier", "read", doc=result["esafepos_supplier"]):
        for key in ("esafepos_supplier", "esafepos_supplier_start", "esafepos_supplier_end", "esafepos_supplier_reference"):
            result[key] = None
    return result


@frappe.whitelist()
def list_claims(pos_profile, customer=None, status="", start=0):
    profile = _context(pos_profile)
    filters = {"company": profile.company, "esafepos_profile": profile.name}
    if customer:
        frappe.get_doc("Customer", customer).check_permission("read")
        filters["customer"] = customer
    if status:
        if status not in STAGES:
            frappe.throw(_("Choose a valid warranty stage."))
        filters["esafepos_service_stage"] = status
    names = frappe.get_list("Warranty Claim", filters=filters, pluck="name", order_by="modified desc",
                           limit_start=max(0, cint(start)), limit_page_length=21)
    rows = []
    for name in names[:20]:
        try:
            rows.append(_serialize(_claim(profile, name)))
        except frappe.PermissionError:
            continue
    return {"items": rows, "has_more": len(names) > 20}


@frappe.whitelist()
def get_claim(pos_profile, name):
    profile = _context(pos_profile)
    doc = _claim(profile, name)
    result = _serialize(doc)
    # The claim/source permission checks above authorize only this record's timeline.
    result["history"] = list(reversed(frappe.get_all("Comment", filters={"reference_doctype": "Warranty Claim", "reference_name": name,
        "comment_type": "Comment"}, fields=["content", "creation", "comment_by"], order_by="creation desc", limit_page_length=100)))
    for entry in result["history"]:
        entry["content"] = unescape(strip_html(entry["content"] or ""))
    return result


@frappe.whitelist(methods=["POST"])
def create_claim(pos_profile, source_type, source_name, source_row, serial_no, complaint, request_id):
    profile = _context(pos_profile)
    _require(can_manage())
    serial_no = _reference(serial_no)
    source_row = _reference(source_row)
    if not isinstance(complaint, str) or not complaint.strip() or len(complaint) > 5000:
        frappe.throw(_("Describe the fault in 1 to 5000 characters."))
    complaint = complaint.strip()
    identity, fingerprint = _identity(request_id, [pos_profile, source_type, source_name, source_row, serial_no, complaint])
    source = _source(profile, source_type, source_name)
    frappe.db.sql("select name from `tabSerial No` where name=%s for update", (serial_no,))
    prior = frappe.db.get_value("Warranty Claim", {"esafepos_request_key": identity}, "name")
    if prior:
        doc = _claim(profile, prior)
        if doc.esafepos_request_hash != fingerprint:
            frappe.throw(_("This warranty retry identity was used for different data."))
        return _serialize(doc)
    row = next((entry for entry in source.items if entry.name == source_row), None)
    if not row:
        frappe.throw(_("The original sale row no longer exists."))
    entitlement = _entitlement(source, row, serial_no)
    serial = frappe.get_doc("Serial No", serial_no)
    if entitlement["returned"]:
        frappe.throw(_("This serial has already been returned. Use its replacement sale, if any."))
    if frappe.db.exists("Warranty Claim", {"serial_no": serial_no, "status": ["not in", ["Closed", "Cancelled"]]}):
        frappe.throw(_("This serial already has an open warranty claim. Review the existing claim."))
    doc = frappe.get_doc({"doctype": "Warranty Claim", "customer": source.customer, "company": profile.company,
        "serial_no": serial_no, "item_code": row.item_code, "item_name": row.item_name, "complaint": escape(complaint),
        "complaint_date": nowdate(), "status": "Open", "warranty_expiry_date": entitlement["end_date"],
        "warranty_amc_status": "Under Warranty" if entitlement["covered"] else "Out of Warranty",
        "esafepos_profile": profile.name, "esafepos_source_type": source_type, "esafepos_source_name": source_name,
        "esafepos_source_row": source_row, "esafepos_warranty_start": entitlement["start_date"],
        "esafepos_warranty_estimated": int(entitlement["historical_estimate"]),
        "esafepos_service_stage": "Received", "esafepos_supplier": serial.get("esafepos_warranty_supplier"),
        "esafepos_supplier_start": serial.get("esafepos_supplier_warranty_start"),
        "esafepos_supplier_end": serial.get("esafepos_supplier_warranty_end"),
        "esafepos_replacement_policy": "New warranty from replacement sale date",
        "esafepos_request_key": identity, "esafepos_request_hash": fingerprint})
    doc.check_permission("create")
    doc.insert()
    _audit(doc, "Warranty claim received", profile.name)
    return _serialize(doc)


def _audit(doc, message, profile):
    from esafepos.api.audit import log
    doc.add_comment("Comment", escape(message))
    log(message, reference_doctype="Warranty Claim", reference_name=doc.name, pos_profile=profile)


def _validate_resolution(profile, claim, outcome, values):
    if outcome not in ("Replaced", "Refunded"):
        return
    returned = _source(profile, values.get("return_type"), values.get("return_name"), allow_return=True)
    original = _source(profile, claim.esafepos_source_type, claim.esafepos_source_name)
    valid_source = (returned.doctype == original.doctype and returned.get("return_against") == original.name)
    if original.doctype == "POS Invoice" and original.get("consolidated_invoice"):
        valid_source = valid_source or (returned.doctype == "Sales Invoice" and returned.get("return_against") == original.consolidated_invoice)
    if (not returned.get("is_return") or not valid_source or returned.customer != claim.customer
            or not any(claim.serial_no in row_serials(row) for row in returned.items)):
        frappe.throw(_("Link the submitted return of this exact serial against the original sale."))
    if outcome == "Refunded":
        return
    replacement = _source(profile, values.get("replacement_type"), values.get("replacement_name"))
    serial_no = values.get("replacement_serial")
    if replacement.customer != claim.customer or replacement.name == claim.esafepos_source_name or serial_no == claim.serial_no:
        frappe.throw(_("Choose a new replacement sale for the same customer and a different serial."))
    row = next((entry for entry in replacement.items if serial_no in row_serials(entry)), None)
    if not row or _returned(replacement, serial_no):
        frappe.throw(_("The replacement serial must be on the submitted sale and must not have been returned."))
    if getdate(replacement.posting_date) < getdate(claim.complaint_date):
        frappe.throw(_("The replacement sale cannot predate the claim."))
    frappe.db.sql("select name from `tabSerial No` where name=%s for update", (serial_no,))
    if frappe.db.exists("Warranty Claim", {"esafepos_replacement_type": replacement.doctype,
            "esafepos_replacement_name": replacement.name, "esafepos_replacement_serial": serial_no,
            "name": ["!=", claim.name], "status": ["!=", "Cancelled"]}):
        frappe.throw(_("This replacement sale unit is already linked to another claim."))
    replacement.check_permission("write")
    serial = frappe.get_doc("Serial No", serial_no)
    serial.check_permission("write")
    days = cint(row.get("esafepos_warranty_days")) if row.get("esafepos_warranty_recorded") else item_days(frappe.get_cached_doc("Item", row.item_code))
    terms = row.get("esafepos_warranty_terms") if row.get("esafepos_warranty_recorded") else frappe.get_cached_doc("Item", row.item_code).get("esafepos_warranty_terms")
    start = replacement.posting_date
    end = add_days(start, days) if days else None
    frappe.db.set_value(row.doctype, row.name, {"esafepos_warranty_recorded": 1,
        "esafepos_warranty_days": days, "esafepos_warranty_start_date": start,
        "esafepos_warranty_end_date": end, "esafepos_warranty_terms": terms}, update_modified=False)
    frappe.db.set_value("Serial No", serial_no, {"warranty_period": days, "warranty_expiry_date": end}, update_modified=False)


@frappe.whitelist(methods=["POST"])
def update_claim(pos_profile, name, values, expected_modified, request_id):
    profile = _context(pos_profile)
    _require(can_manage("write"))
    try:
        values = json.loads(values) if isinstance(values, str) else values
    except (ValueError, TypeError):
        values = None
    if not isinstance(values, dict):
        frappe.throw(_("Send valid warranty claim details."))
    allowed = {"stage", "outcome", "resolution_details", "supplier_reference", "return_type", "return_name",
               "replacement_type", "replacement_name", "replacement_serial"}
    if set(values) - allowed or any(not isinstance(value, str) or len(value) > 5000 for value in values.values()):
        frappe.throw(_("Unsupported warranty claim details."))
    identity, fingerprint = _identity(request_id, [pos_profile, name, values, str(expected_modified)])
    doc = _claim(profile, name, write=True)
    if doc.get("esafepos_last_key") == identity:
        if doc.esafepos_last_hash != fingerprint:
            frappe.throw(_("This warranty action identity was used for different data."))
        return _serialize(doc)
    if str(doc.modified) != str(expected_modified):
        frappe.throw(_("This claim changed. Reload it before saving."))
    if doc.status in ("Closed", "Cancelled"):
        frappe.throw(_("This claim is already closed. Create a new claim for another fault."))
    stage = values.get("stage")
    outcome = values.get("outcome", "")
    resolution = values.get("resolution_details", "").strip()
    if stage not in STAGES or (outcome and outcome not in OUTCOMES):
        frappe.throw(_("Choose a valid service stage and outcome."))
    if stage == "Closed" and (not outcome or not resolution):
        frappe.throw(_("Closing a claim requires an outcome and resolution details."))
    if stage == "Cancelled" and not resolution:
        frappe.throw(_("Record why the claim was cancelled."))
    if stage == "Closed":
        _validate_resolution(profile, doc, outcome, values)
    doc.esafepos_service_stage = stage
    doc.status = "Closed" if stage == "Closed" else "Cancelled" if stage == "Cancelled" else "Open" if stage == "Received" else "Work In Progress"
    doc.esafepos_outcome = outcome if stage == "Closed" else ""
    doc.resolution_details = resolution
    supplier = doc.get("esafepos_supplier")
    if supplier and not frappe.has_permission("Supplier", "read", doc=supplier):
        if values.get("supplier_reference"):
            frappe.throw(_("Supplier read access is required to change its claim reference."), frappe.PermissionError)
    else:
        doc.esafepos_supplier_reference = values.get("supplier_reference", "").strip()[:140]
    for key in ("return_type", "return_name"):
        doc.set("esafepos_" + key, (values.get(key) or None) if stage == "Closed" and outcome in ("Replaced", "Refunded") else None)
    for key in ("replacement_type", "replacement_name", "replacement_serial"):
        doc.set("esafepos_" + key, (values.get(key) or None) if stage == "Closed" and outcome == "Replaced" else None)
    doc.esafepos_replacement_key = (hashlib.sha256(json.dumps([values.get("replacement_type"),
        values.get("replacement_name"), values.get("replacement_serial")]).encode()).hexdigest()
        if stage == "Closed" and outcome == "Replaced" else None)
    if stage == "Closed":
        doc.resolution_date = now_datetime()
        doc.resolved_by = frappe.session.user
    doc.esafepos_last_key, doc.esafepos_last_hash = identity, fingerprint
    doc.save()
    links = ["{0}: {1}".format(key.replace("_", " "), values[key]) for key in
             ("return_name", "replacement_name", "replacement_serial") if values.get(key)]
    if values.get("supplier_reference"):
        links.append("Supplier follow-up recorded")
    _audit(doc, "Warranty: {0}{1}. {2} {3}".format(stage, " / " + outcome if outcome else "", resolution, "; ".join(links)), profile.name)
    return _serialize(doc)


@frappe.whitelist()
def item_settings(pos_profile, item_code):
    _context(pos_profile)
    item = frappe.get_doc("Item", item_code)
    item.check_permission("read")
    return {"item_code": item.name, "has_serial_no": bool(item.has_serial_no), "warranty_days": item_days(item),
        "supplier_warranty_days": cint(item.get("esafepos_supplier_warranty_days")),
        "terms": item.get("esafepos_warranty_terms") or "", "can_edit": bool(item.has_permission("write"))}


@frappe.whitelist(methods=["POST"])
def save_item_settings(pos_profile, item_code, warranty_days, supplier_warranty_days=0, terms="", has_serial_no=1):
    profile = _context(pos_profile)
    item = frappe.get_doc("Item", item_code)
    item.check_permission("write")
    days, supplier_days = _days(warranty_days), _days(supplier_warranty_days)
    if str(has_serial_no) not in ("0", "1"):
        frappe.throw(_("Choose whether this item uses serial tracking."))
    if not isinstance(terms, str) or len(terms) > 5000:
        frappe.throw(_("Warranty terms must be at most 5000 characters."))
    if (days or supplier_days) and not cint(has_serial_no):
        frappe.throw(_("Enable serial tracking before configuring unit warranties."))
    item.has_serial_no = cint(has_serial_no)
    for field in ("warranty_period", "warranty_days"):
        if frappe.get_meta("Item").has_field(field):
            item.set(field, days)
    item.esafepos_supplier_warranty_days = supplier_days
    item.esafepos_warranty_terms = terms.strip()
    item.save()
    from esafepos.api.audit import log
    log("Item warranty settings updated", reference_doctype="Item", reference_name=item.name, pos_profile=profile.name)
    return item_settings(pos_profile, item_code)
