# Copyright (c) 2026 Esafe (PVT) LTD
# SPDX-License-Identifier: AGPL-3.0-only
# "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
"""The clearing tender an exchange settles through.

An exchange is two ERPNext documents: a credit note for what came back and a
sale for what the customer took instead. Only the DIFFERENCE between them ever
touches the drawer, so the matched part has to settle somewhere that is not
cash and not a card, or the Z-report would show a refund and a collection that
never happened and the card terminal would never agree.

That somewhere is a clearing Mode of Payment, "Exchange", backed by a Bank-type asset
clearing account. The credit note pays into it, the new sale pays out of it, and the two
cancel inside the same transaction: the account is back to zero the moment the
exchange finishes. Anything left over (the customer took something cheaper) is
refunded by the normal refund rules instead, it never sits in the clearing
account.

Provisioned on first use, exactly like gift cards and store credit.
"""

import frappe
from frappe import _

MODE_OF_PAYMENT = "Exchange"
ACCOUNT_NAME = "POS Exchange Clearing"


def _get_or_create_account(company):
    from esafepos.credit_sales import _bank_parent, _valid_payment_account

    abbr = frappe.get_cached_value("Company", company, "abbr")
    # Preserve the legacy liability ledger and its historical postings.
    legacy = "{0} - {1}".format(ACCOUNT_NAME, abbr)
    if frappe.db.exists("Account", legacy) and _valid_payment_account(legacy, company):
        return legacy
    name = "POS Exchange Payment Clearing"
    account = "{0} - {1}".format(name, abbr)
    if frappe.db.exists("Account", account):
        if not _valid_payment_account(account, company):
            frappe.throw(_("{0} must be an enabled Bank or Cash ledger for {1}.").format(account, company))
        return account
    parent = _bank_parent(company)
    if not parent:
        frappe.throw(_("No asset account group found for {0}").format(company))
    return frappe.get_doc({
        "doctype": "Account",
        "account_name": name,
        "parent_account": parent,
        "company": company,
        "root_type": "Asset",
        "account_type": "Bank",
        "account_currency": frappe.get_cached_value("Company", company, "default_currency"),
    }).insert(ignore_permissions=True).name


def ensure_setup(company):
    """The Exchange mode of payment, mapped to this company's clearing account."""
    from esafepos.internal_accounts import fill_required_custom_fields
    from esafepos.credit_sales import _valid_payment_account

    if not frappe.db.exists("Mode of Payment", MODE_OF_PAYMENT):
        account = _get_or_create_account(company)
        mop = frappe.get_doc(
            {
                "doctype": "Mode of Payment",
                "mode_of_payment": MODE_OF_PAYMENT,
                "type": "General",
                "enabled": 1,
                "accounts": [{"company": company, "default_account": account}],
            }
        )
        fill_required_custom_fields(mop, MODE_OF_PAYMENT)
        mop.insert(ignore_permissions=True)
        return account

    mop = frappe.get_doc("Mode of Payment", MODE_OF_PAYMENT)
    row = next((r for r in mop.accounts if r.company == company), None)
    account = (
        row.default_account if row and _valid_payment_account(row.default_account, company)
        else _get_or_create_account(company)
    )
    changed = False
    if row is None:
        mop.append("accounts", {"company": company, "default_account": account})
        changed = True
    # ERPNext validates every company row, including legacy mappings elsewhere.
    # Keep valid custom ledgers and leave historical liability accounts intact.
    for mapping in mop.accounts:
        if not _valid_payment_account(mapping.default_account, mapping.company):
            mapping.default_account = (
                account if mapping.company == company else _get_or_create_account(mapping.company)
            )
            changed = True
    if changed:
        fill_required_custom_fields(mop, MODE_OF_PAYMENT)
        mop.save(ignore_permissions=True)
    return account
