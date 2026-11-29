"""Customer-safe B2B documents, expiring links and PDF exports.

Public access is a document-specific HMAC capability. It never grants Desk or
arbitrary customer access. Financial posting is outside this module.
"""
import base64
import hashlib
import hmac
import json
import re
import time
from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, get_url, nowdate, now_datetime, strip_html

from esafepos.api.b2b import context, customer_doc, document
from esafepos.features import enabled

SETTLEMENT = "EsafePOS B2B Settlement"
TYPES = {"I": "Sales Invoice", "Q": "Quotation", "O": "Sales Order", "D": "Delivery Note", "R": SETTLEMENT, "P": "Payment Entry"}
CODES = {kind: code for code, kind in TYPES.items()}
LIFETIME = 30 * 24 * 60 * 60


class InvalidB2BLink(Exception):
    pass


def _party(doc):
    if doc.doctype == "Quotation":
        return doc.get("party_name") if doc.get("quotation_to") == "Customer" else None
    if doc.doctype == "Payment Entry":
        return doc.get("party") if doc.get("party_type") == "Customer" and doc.get("payment_type") == "Receive" else None
    return doc.get("customer")


def _origin(doc, fallback):
    return doc.get("esafepos_b2b_profile") or doc.get("pos_profile") or fallback


def _authorize(pos_profile, doctype, name):
    profile, currency = context(pos_profile)
    if doctype not in CODES:
        frappe.throw(_("This B2B document cannot be shared."), frappe.PermissionError)
    if doctype in (SETTLEMENT, "Payment Entry"):
        from esafepos.api.b2b_payments import _pay_context, settlement_receipt
        _pay_context(pos_profile)
        if doctype == SETTLEMENT:
            settlement_receipt(pos_profile, name)
        doc = frappe.get_doc(doctype, name)
        doc.check_permission("read")
        if doc.company != profile.company or not _party(doc):
            frappe.throw(_("Choose a customer receipt in this company."), frappe.PermissionError)
        if doctype == "Payment Entry" and doc.docstatus != 1:
            frappe.throw(_("Only submitted customer payment receipts can be shared."))
        from esafepos.api.permissions import assert_outlet
        assert_outlet(_origin(doc, pos_profile))
    else:
        doc = document(pos_profile, doctype, name)
        if cint(doc.get("is_pos")):
            frappe.throw(_("Share POS receipts from the receipt screen."))
    doc.check_permission("print")
    customer_doc(_party(doc))
    if doc.docstatus == 2:
        frappe.throw(_("Cancelled documents cannot be shared."))
    if doc.doctype != SETTLEMENT and doc.docstatus == 0 and not cint(frappe.db.get_single_value("Print Settings", "allow_print_for_draft")):
        frappe.throw(_("Enable draft printing in ERPNext Print Settings before exporting a draft."))
    return doc, _origin(doc, pos_profile)


def _signature(doc, profile, expires, balance):
    from esafepos.digital_receipts import _secret
    payload = json.dumps(["esafepos-b2b-share-v1", doc.doctype, doc.name, doc.company, _party(doc), profile,
                          int(expires), bool(balance)], ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(hmac.new(_secret(), payload, hashlib.sha256).digest()).decode("ascii").rstrip("=")


def _active(doc):
    if not _party(doc) or doc.docstatus == 2:
        return False
    if doc.doctype != SETTLEMENT:
        return doc.docstatus == 1 and not cint(doc.get("is_pos"))
    rows = json.loads(doc.get("rows") or "[]")
    for row in rows:
        if row.get("payment") and frappe.db.get_value("Payment Entry", row["payment"], "docstatus") == 1:
            return True
        if row.get("cheque") and frappe.db.get_value("EsafePOS Customer Cheque", row["cheque"], "status") in ("Received", "Deposited", "Cleared"):
            return True
        if row.get("source_doctype") in ("Payment Entry", "Journal Entry", "Sales Invoice") and row.get("source"):
            if frappe.db.get_value(row["source_doctype"], row["source"], "docstatus") == 1:
                return True
    return False


def _link_args(doc, profile, balance):
    expires = int(time.time()) + LIFETIME
    return {"t": CODES[doc.doctype], "i": doc.name, "p": profile, "e": expires,
            "b": 1 if balance else 0, "s": _signature(doc, profile, expires, balance)}


def _verified(t, i, p, e, b, s):
    if t not in TYPES or not i or not p or not s or str(b) not in ("0", "1"):
        raise InvalidB2BLink()
    try:
        expires = int(e)
    except (ValueError, TypeError):
        raise InvalidB2BLink()
    if expires < int(time.time()):
        raise InvalidB2BLink()
    if not frappe.db.exists(TYPES[t], i):
        raise InvalidB2BLink()
    doc = frappe.get_doc(TYPES[t], i)
    if not hmac.compare_digest(_signature(doc, p, expires, str(b) == "1").encode("ascii"), str(s).encode("utf-8")):
        raise InvalidB2BLink()
    if _origin(doc, p) != p or frappe.get_cached_value("POS Profile", p, "company") != doc.company:
        raise InvalidB2BLink()
    if not enabled("enable_regular_invoices") or not _active(doc):
        raise InvalidB2BLink()
    return doc


def _plain(value):
    text = re.sub(r"(?i)<br\s*/?>|</p\s*>", "\n", str(value or ""))
    return strip_html(text)[:12000]


def _balance(customer, company):
    if not enabled("enable_customer_balances"):
        return None
    from esafepos.credit_sales import owed
    balance = owed(customer, company)
    currency = frappe.get_cached_value("Company", company, "default_currency")
    overdue = frappe.db.sql(
        """select sum(case when a.account_currency = %(currency)s then si.outstanding_amount
                    else si.outstanding_amount * ifnull(nullif(si.conversion_rate, 0), 1) end)
           from `tabSales Invoice` si join `tabAccount` a on a.name = si.debit_to
           where si.company = %(company)s and si.customer = %(customer)s and si.docstatus = 1
             and si.outstanding_amount > 0 and si.due_date < %(today)s""",
        {"company": company, "customer": customer, "currency": currency, "today": nowdate()},
    )
    pending = 0
    if enabled("enable_cheque_tracking") and frappe.db.table_exists("EsafePOS Customer Cheque"):
        rows = frappe.db.sql("""select sum(amount) from `tabEsafePOS Customer Cheque`
            where company = %s and customer = %s and status in ('Received', 'Deposited')""", (company, customer))
        pending = flt(rows[0][0]) if rows else 0
    return {"outstanding": max(0, flt(balance)), "credit": max(0, -flt(balance)),
            "overdue": flt(overdue[0][0]) if overdue else 0, "pending_cheques": pending,
            "currency": currency, "refreshed_at": str(now_datetime())}


def _allocations(rows, customer, company):
    result = []
    for row in rows[:200]:
        kind = row.get("reference_doctype") or row.get("doctype")
        name = row.get("reference_name") or row.get("name")
        if kind not in ("Sales Invoice", "Sales Order", "Journal Entry") or not name:
            continue
        source = frappe.get_doc(kind, name)
        party = source.get("customer") if kind != "Journal Entry" else source.get("esafepos_credit_customer")
        if source.company != company or party != customer:
            continue
        result.append({"doctype": kind, "name": name, "amount": flt(row.get("allocated_amount") or row.get("amount"))})
    return result


def _payment_row(payment, customer, company):
    if payment.company != company or _party(payment) != customer:
        frappe.throw(_("The payment belongs to another customer or company."), frappe.PermissionError)
    return {"method": payment.get("mode_of_payment") or _("Payment"), "amount": flt(payment.get("paid_amount")),
            "reference": payment.get("reference_no") or "", "reference_date": str(payment.get("reference_date") or ""),
            "bank": "", "status": _("Posted") if payment.docstatus == 1 else _("Cancelled"), "kind": "posted" if payment.docstatus == 1 else "cancelled",
            "allocations": _allocations(payment.get("references") or [], customer, company)}


def _receipt_rows(doc):
    customer = _party(doc)
    if doc.doctype == "Payment Entry":
        return [_payment_row(doc, customer, doc.company)]
    result = []
    for raw in json.loads(doc.get("rows") or "[]")[:20]:
        if raw.get("payment"):
            row = _payment_row(frappe.get_doc("Payment Entry", raw["payment"]), customer, doc.company)
        elif raw.get("cheque"):
            cheque = frappe.get_doc("EsafePOS Customer Cheque", raw["cheque"])
            if cheque.company != doc.company or cheque.customer != customer:
                frappe.throw(_("The cheque belongs to another customer or company."), frappe.PermissionError)
            state = cheque.status
            row = {"method": _("Cheque"), "amount": flt(cheque.amount), "reference": cheque.reference_no,
                   "reference_date": str(cheque.cheque_date), "bank": cheque.bank,
                   "status": _("Awaiting clearance") if state in ("Received", "Deposited") else _(state),
                   "kind": "pending" if state in ("Received", "Deposited") else ("posted" if state == "Cleared" else "cancelled"),
                   "allocations": _allocations(raw.get("allocations") or [], customer, doc.company)}
        else:
            kind = raw.get("source_doctype")
            if kind not in ("Payment Entry", "Journal Entry", "Sales Invoice") or not raw.get("source"):
                frappe.throw(_("This advance receipt has no valid source."))
            source = frappe.get_doc(kind, raw["source"])
            party = _party(source) if kind in ("Payment Entry", "Sales Invoice") else source.get("esafepos_credit_customer")
            if source.company != doc.company or party != customer:
                frappe.throw(_("The advance belongs to another customer or company."), frappe.PermissionError)
            active = source.docstatus == 1
            row = {"method": _("Credit note") if kind == "Sales Invoice" else _("Existing advance"), "amount": flt(raw.get("amount")), "reference": raw.get("source") or "",
                   "reference_date": "", "bank": "", "status": (_("Credit allocation recorded") if kind == "Sales Invoice" else _("Advance allocation recorded")) if active else _("Source cancelled"),
                   "kind": "advance" if active else "cancelled",
                   "allocations": _allocations(raw.get("allocations") or [], customer, doc.company)}
        result.append(row)
    return result


def _payload(doc, profile, include_balance=True):
    from esafepos.api.settings import effective_receipt
    from esafepos.digital_receipts import _safe_logo
    customer = _party(doc)
    settings = effective_receipt(profile)
    currency = doc.get("currency") or doc.get("paid_from_account_currency") or frappe.get_cached_value("Company", doc.company, "default_currency")
    receipt = doc.doctype in (SETTLEMENT, "Payment Entry")
    value = {"doctype": doc.doctype, "name": doc.name, "title": _("Payment receipt") if receipt else (_("Credit Note") if cint(doc.get("is_return")) else _(doc.doctype)),
             "return_against": doc.get("return_against") or "", "is_return": bool(cint(doc.get("is_return"))),
             "company": doc.company, "customer": customer,
             "customer_name": frappe.get_cached_value("Customer", customer, "customer_name") or customer,
             "date": str(doc.get("posting_date") or doc.get("transaction_date") or ""), "due_date": str(doc.get("due_date") or ""),
             "currency": currency, "status": _("Draft") if doc.docstatus == 0 and not receipt else _plain(doc.get("status") or "Submitted"),
             "draft": doc.docstatus == 0 and not receipt, "receipt": receipt,
             "mobile": doc.get("contact_mobile") or frappe.get_cached_value("Customer", customer, "mobile_no") or "",
             "logo": _safe_logo(settings.get("receipt_logo")), "address": _plain(settings.get("receipt_address")),
             "company_tax_id": _plain(frappe.get_cached_value("Company", doc.company, "tax_id")),
             "customer_tax_id": _plain(doc.get("tax_id") or frappe.get_cached_value("Customer", customer, "tax_id")),
             "billing_address": _plain(doc.get("address_display")), "shipping_address": _plain(doc.get("shipping_address")),
             "contact": _plain(doc.get("contact_display")),
             "header": _plain(settings.get("receipt_header")), "footer": _plain(settings.get("receipt_footer")),
             "po_no": _plain(doc.get("po_no")), "terms": _plain(doc.get("terms")), "note": _plain(doc.get("remarks")),
             "items": [], "taxes": [], "payments": [], "account": _balance(customer, doc.company) if include_balance else None,
             "refreshed_at": str(now_datetime()), "invoice_outstanding": flt(doc.get("outstanding_amount")) if doc.doctype == "Sales Invoice" else None}
    value["invoice_outstanding_currency"] = (doc.get("party_account_currency") or frappe.get_cached_value("Account", doc.get("debit_to"), "account_currency") or currency) if doc.doctype == "Sales Invoice" else currency
    if receipt:
        value["payments"] = _receipt_rows(doc)
        value["total"] = flt(doc.get("amount") if doc.doctype == SETTLEMENT else doc.get("paid_amount"))
        value["posted_total"] = sum(row["amount"] for row in value["payments"] if row["kind"] == "posted")
        value["pending_total"] = sum(row["amount"] for row in value["payments"] if row["kind"] == "pending")
        value["advance_applied"] = sum(row["amount"] for row in value["payments"] if row["kind"] == "advance")
    else:
        for row in doc.get("items") or []:
            value["items"].append({key: _plain(row.get(key)) for key in ("item_code", "item_name", "description", "uom")})
            value["items"][-1].update({key: flt(row.get(key)) for key in ("qty", "price_list_rate", "rate", "discount_amount", "discount_percentage", "amount")})
        value["taxes"] = [{"description": _plain(row.get("description")), "amount": flt(row.get("tax_amount_after_discount_amount") if row.get("tax_amount_after_discount_amount") is not None else row.get("tax_amount"))} for row in doc.get("taxes") or []]
        value["net_total"], value["tax_total"] = flt(doc.get("net_total")), flt(doc.get("total_taxes_and_charges"))
        value["additional_discount"] = flt(doc.get("discount_amount"))
        value["rounding"] = 0 if cint(doc.get("disable_rounded_total")) else flt(doc.get("rounding_adjustment"))
        value["total"] = flt(doc.get("rounded_total")) if not cint(doc.get("disable_rounded_total")) and doc.get("rounded_total") is not None else flt(doc.get("grand_total"))
    return value


def _render(value, pdf_url=None, public=False):
    return frappe.render_template("templates/print_formats/b2b_share.html", {
        "shared": value, "valid": True, "public": public, "pdf_url": pdf_url,
        "money": lambda amount, currency=None: fmt_money(flt(amount), currency=currency or value["currency"]),
    })


def _details(doc, profile):
    from esafepos.api.messaging import config
    settings = config()
    include_balance = enabled("enable_customer_balances")
    value = _payload(doc, profile, include_balance)
    args = _link_args(doc, profile, include_balance) if _active(doc) else None
    url = "{0}/b2b-invoice?{1}".format(get_url().rstrip("/"), urlencode(args)) if args else None
    message = _("Hello {0},\nYour {1} {2} from {3}.\nTotal: {4}").format(value["customer_name"], value["title"], value["name"], value["company"], fmt_money(value["total"], currency=value["currency"]))
    if value["draft"]:
        message = _("DRAFT — not submitted") + "\n" + message
    if value["invoice_outstanding"] is not None:
        label = _("Credit available: {0}") if value["is_return"] else _("Invoice outstanding: {0}")
        message += "\n" + label.format(fmt_money(abs(value["invoice_outstanding"]) if value["is_return"] else value["invoice_outstanding"], currency=value["invoice_outstanding_currency"]))
    if value["account"]:
        account = value["account"]
        message += "\n" + _("Customer outstanding: {0}").format(fmt_money(account["outstanding"], currency=account["currency"]))
        if account["credit"]:
            message += "\n" + _("Customer credit: {0}").format(fmt_money(account["credit"], currency=account["currency"]))
        if account["pending_cheques"]:
            message += "\n" + _("Cheques awaiting clearance: {0}").format(fmt_money(account["pending_cheques"], currency=account["currency"]))
        message += "\n" + _("Balance updated: {0}").format(account["refreshed_at"])
    if value["receipt"]:
        message += "\n" + _("Posted payments: {0}").format(fmt_money(value["posted_total"], currency=value["currency"]))
    if url:
        message += "\n" + url
    return {"document": value, "html": _render(value), "url": url, "message": message, "mobile": value["mobile"],
            "expires": args["e"] if args else None, "country_code": settings.get("country_code") or "94",
            "whatsapp_enabled": bool(cint(settings.get("enabled")) and cint(settings.get("whatsapp_enabled"))),
            "image_sharing_enabled": bool(cint(settings.get("image_enabled")))}


@frappe.whitelist()
def prepare(pos_profile, doctype, name):
    doc, profile = _authorize(pos_profile, doctype, name)
    return _details(doc, profile)


def _pdf(html):
    from frappe.utils.pdf import get_pdf
    content = get_pdf(html, {"page-size": "A4", "margin-top": "10mm", "margin-bottom": "10mm", "margin-left": "10mm", "margin-right": "10mm"})
    if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
        frappe.throw(_("The PDF could not be prepared. Retry or use the document link."))
    if len(content) > 10 * 1024 * 1024:
        frappe.throw(_("The PDF is too large. Use the document link instead."))
    return content


def _filename(name):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(name))[:120] or "b2b-document"


@frappe.whitelist()
def export_pdf(pos_profile, doctype, name):
    doc, profile = _authorize(pos_profile, doctype, name)
    details = _details(doc, profile)
    return {"data": base64.b64encode(_pdf(details["html"])).decode("ascii"), "filename": _filename(doc.name) + ".pdf", "details": details}


def public_document(t, i, p, e, b, s):
    doc = _verified(t, i, p, e, b, s)
    return _payload(doc, p, str(b) == "1")


@frappe.whitelist(allow_guest=True, methods=["GET"])
def public_pdf(t=None, i=None, p=None, e=None, b=None, s=None):
    from frappe.utils.response import build_response
    try:
        value = public_document(t, i, p, e, b, s)
    except InvalidB2BLink:
        frappe.throw(_("This customer document link is invalid, expired, or unavailable."), frappe.PermissionError)
    content = _pdf(_render(value))
    frappe.local.response.filename = _filename(value["name"]) + ".pdf"
    frappe.local.response.filecontent = content
    frappe.local.response.type = "download"
    frappe.local.response.display_content_as = "attachment"
    frappe.local.no_cache = 1
    response = build_response("download")
    response.headers.update({"Cache-Control": "no-store, private", "Referrer-Policy": "no-referrer"})
    return response
