"""Public B2B customer view. No invoice-name-only or session-based access."""
from urllib.parse import urlencode

import frappe
from esafepos.api.b2b_sharing import InvalidB2BLink, public_document
from frappe.utils import flt, fmt_money

no_cache = 1


def get_context(context):
    context.no_cache, context.no_breadcrumbs = 1, True
    context.valid, context.public = False, True
    args = {key: frappe.form_dict.get(key) for key in ("t", "i", "p", "e", "b", "s")}
    try:
        context.shared = public_document(**args)
        context.valid = True
        context.title = context.shared["name"]
        context.money = lambda amount, currency=None: fmt_money(flt(amount), currency=currency or context.shared["currency"])
        context.pdf_url = "/api/method/esafepos.api.b2b_sharing.public_pdf?" + urlencode(args)
    except InvalidB2BLink:
        context.title = "Customer document unavailable"
    return context
