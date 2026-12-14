# Copyright (c) 2026 Esafe (PVT) LTD
# SPDX-License-Identifier: AGPL-3.0-only
# "ESAFEPOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
"""Who may do what at the till.

A shop restricts an action by adding rows to **Who can do what** in EsafePOS
Settings. A row names a ROLE or a PERSON, and any matching row passes, so
"the shift supervisors plus Fatima" is two rows, not a special role invented
for one person. Capabilities in CLOSED_BY_DEFAULT require a matching rule.
A System / EsafePOS Manager always passes the POS capability check.

Every check is enforced HERE, server-side, and mirrored to the UI through
session.get_user_permissions so the till can hide what a cashier may not do.
The UI copy is a convenience, this module is the authority.

The four single-role fields that came before (price_edit_role, return_role,
return_exceed_role, exchange_role) are still read as a fallback, so a site that
has not migrated its settings yet keeps exactly the behaviour it had.
"""

import frappe

MANAGER_ROLES = {"System Manager", "EsafePOS Manager"}

# The stored label of each capability (the Select on POS Capability Rule) and
# the legacy single-role field it replaced.
PRICE_EDIT = "Edit price / discount"
ITEM_PRICE_EDIT = "Edit item selling prices"
ITEM_CREATE = "Create items"
ITEM_STOCK_VIEW = "View warehouse stock"
ITEM_STOCK_ADJUST = "Adjust warehouse stock"
ITEM_STOCK_TRANSFER = "Transfer warehouse stock"
ITEM_STOCK_RECEIVE = "Receive warehouse stock"
BUYING = "Manage buying and suppliers"
WARRANTY = "Manage warranty claims"
RETURN = "Make returns"
RETURN_EXCEED = "Return past the window"
EXCHANGE = "Exchange goods"
CASH_MOVEMENT = "Cash in / out"
# Since 0.61.0 apart (esafepos.cash_out): taking money out is the risk, putting
# it in is not. A site's rows on CASH_MOVEMENT still count for both until the
# patch v0_61.split_cash_capability turns them into one row of each.
CASH_IN = "Cash in"
CASH_OUT = "Cash out"
REPRINT = "Reprint a receipt"
OPEN_REGISTER = "Open the register"
CLOSE_REGISTER = "Close the register"
DELETE_SALES = "Permanently delete sales"
HOLD_GOODS = "Hold goods for a customer"
SALES_BY_PERSON = "See sales by salesperson"
SYSTEM_CHECK = "See the system check"
SELL_ON_ACCOUNT = "Sell on account"
TAKE_PAYMENTS = "Take customer payments"
SET_CREDIT = "Set a customer's credit"
# The reports in Insights (0.62.0, esafepos.api.reports).
SALES_REPORTS = "See sales reports"
CASHIER_REPORT = "See cashier performance"
PROFIT = "See profit"
# Barcode and price labels (0.67.0, esafepos.api.labels): open until a shop names someone.
PRINT_LABELS = "Print labels"
# The Lumen Stock phone app (0.68.0, esafepos.api.stock_app): open until a shop
# names someone, ERPNext's own stock permissions decide the rest.
STOCK_APP = "Use the stock app"

LEGACY_FIELD = {
    PRICE_EDIT: "price_edit_role",
    RETURN: "return_role",
    RETURN_EXCEED: "return_exceed_role",
    EXCHANGE: "exchange_role",
}

# Capabilities nobody holds until someone is named. Everything else is open
# until a shop decides otherwise, so installing EsafePOS never locks a till.
# The two reports added in 0.57.0 show staff performance and the state of the
# whole site, so they stay with the managers until a shop names someone. So do
# the three of sales on account (0.60.0): they lend the shop's money. And the
# reports of 0.62.0: the shop's takings and each cashier's record.
CLOSED_BY_DEFAULT = {
    DELETE_SALES,
    RETURN_EXCEED, SALES_BY_PERSON, SYSTEM_CHECK, SELL_ON_ACCOUNT, TAKE_PAYMENTS, SET_CREDIT,
    SALES_REPORTS, CASHIER_REPORT, PROFIT, ITEM_PRICE_EDIT, ITEM_CREATE, ITEM_STOCK_VIEW, ITEM_STOCK_ADJUST, ITEM_STOCK_TRANSFER, ITEM_STOCK_RECEIVE, BUYING,
}
# The reports a holder of the EsafePOS Reports role sees while a shop names
# nobody for them (esafepos.reports_access, 0.65.0): that role exists to read
# them. Once a shop names someone, its rows decide, as for everyone.
REPORTS_ROLE_DEFAULT = {SALES_REPORTS, CASHIER_REPORT, PROFIT, SALES_BY_PERSON}


def _roles(user=None):
    return set(frappe.get_roles(user) if user else frappe.get_roles())


def allowed_companies(user=None):
    """The companies ERPNext's User Permissions hold this user to, or None
    when there is no such permission (every company)."""
    user = user or frappe.session.user
    if user == "Administrator":
        return None
    companies = frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="for_value")
    return set(companies) or None


def can_use_outlet(pos_profile, user=None):
    """Whether this user may work at this outlet: its company allowed by the
    user's permissions, and the user a manager, assigned to the outlet
    (Applicable for Users), or at a shop that assigns nobody."""
    user = user or frappe.session.user
    if not pos_profile:
        return False
    if user == "Administrator":
        return True
    company = frappe.get_cached_value("POS Profile", pos_profile, "company")
    companies = allowed_companies(user)
    if companies is not None and company not in companies:
        return False
    if is_manager(user):
        return True
    assigned = frappe.get_all("POS Profile User", filters={"user": user, "parenttype": "POS Profile"}, pluck="parent")
    return not assigned or pos_profile in assigned


def assert_outlet(pos_profile):
    if not can_use_outlet(pos_profile):
        frappe.throw(
            frappe._("You are not assigned to outlet {0}. Ask an administrator to add you under Applicable for Users.").format(
                pos_profile
            ),
            frappe.PermissionError,
        )


def is_manager(user=None):
    if MANAGER_ROLES & _roles(user):
        return True
    from esafepos import user_access
    access = user_access.assignment(user)
    return bool(access and access["level"] == "Manager")


def _role_setting(field):
    """A role configured in EsafePOS Settings, or None.

    Tolerates a field the site has not migrated yet: Frappe Cloud sometimes
    updates a site by pulling the code WITHOUT running migrate, and a capability
    check that raised "Invalid field name" there would take the whole till down
    instead of falling back to "nobody is restricted"."""
    try:
        return frappe.db.get_single_value("EsafePOS Settings", field)
    except Exception:
        return None


def _rules(capability):
    """The rows naming who may do this, plus the legacy single role if the site
    still has one set and has not written any row for this capability."""
    rows = []
    try:
        settings = frappe.get_cached_doc("EsafePOS Settings")
        rows = [
            r
            for r in (settings.get("capability_rules") or [])
            if (r.get("capability") or "") == capability and (r.get("role") or r.get("user"))
        ]
    except Exception:
        rows = []  # not migrated yet
    if rows:
        return rows
    legacy = LEGACY_FIELD.get(capability)
    role = _role_setting(legacy) if legacy else None
    return [frappe._dict({"capability": capability, "role": role, "user": None})] if role else []


def allowed(capability, user=None):
    """Is this person allowed to do it?"""
    if MANAGER_ROLES & _roles(user):
        return True
    from esafepos import user_access
    access = user_access.assignment(user)
    if access and capability not in access["capabilities"]:
        return False
    rows = _rules(capability)
    if not rows:
        if access:
            return capability in access["capabilities"]
        if capability in REPORTS_ROLE_DEFAULT:
            from esafepos import reports_access

            if reports_access.is_viewer(user):
                return True
        return capability not in CLOSED_BY_DEFAULT
    who = user or frappe.session.user
    roles = _roles(user)
    return any((r.get("user") and r.get("user") == who) or (r.get("role") and r.get("role") in roles) for r in rows)


def can_edit_price(user=None):
    """Apply a manual discount / price edit on a sale line."""
    return allowed(PRICE_EDIT, user)


def can_change_price(profile=None, user=None):
    """Type a new price on a sale line: where the outlet lets its cashiers
    change the rate, the way ERPNext's own POS does (POS Profile, Allow User
    to Edit Rate), for whoever may edit prices (Edit price / discount)."""
    if profile is not None:
        if isinstance(profile, str):
            profile = frappe.get_cached_doc("POS Profile", profile)
        if not frappe.utils.cint(profile.get("allow_rate_change")):
            return False
    return can_edit_price(user)


def can_return(user=None):
    """Create a return (credit note)."""
    return allowed(RETURN, user)


def can_exchange(user=None):
    """Swap goods in one step (a return and a new sale settled together).

    An exchange is a return plus a sale, so whoever does it must be allowed to
    make returns first, whatever the exchange rows say."""
    return can_return(user) and allowed(EXCHANGE, user)


def can_exceed_return_window(user=None):
    """Return a sale PAST the return window without an approval request. Nobody
    does unless a shop names them, managers always do."""
    return allowed(RETURN_EXCEED, user)


def can_hold_goods(user=None):
    """Put goods aside for a customer who pays over time, take an instalment,
    hand the goods over or cancel the hold."""
    return allowed(HOLD_GOODS, user)


def _cash_allowed(capability, user=None):
    """CASH_IN or CASH_OUT by its own rows; a site that has none yet but kept a
    row on the old CASH_MOVEMENT (an update that did not migrate) is held to
    that row, so a shop that had locked the drawer is never opened up."""
    from esafepos import user_access
    access = user_access.assignment(user)
    if access and not _rules(capability) and _rules(CASH_MOVEMENT):
        who, roles = user or frappe.session.user, _roles(user)
        return capability in access["capabilities"] and any(
            r.get("user") == who or (r.get("role") and r.get("role") in roles) for r in _rules(CASH_MOVEMENT)
        )
    if access or is_manager(user) or _rules(capability):
        return allowed(capability, user)
    return allowed(CASH_MOVEMENT, user)


def can_cash_in(user=None):
    """Put money in the drawer mid-shift."""
    return _cash_allowed(CASH_IN, user)


def can_cash_out(user=None):
    """Take money out of the drawer mid-shift."""
    return _cash_allowed(CASH_OUT, user)


def can_move_cash(user=None):
    """Either of the two (the Register page shows the card)."""
    return can_cash_in(user) or can_cash_out(user)


def can_reprint(user=None):
    """Print a receipt again after the sale."""
    return allowed(REPRINT, user)


def can_delete_sales(user=None):
    return is_manager(user) and allowed(DELETE_SALES, user)


def can_open_register(user=None):
    """Open a shift. ERPNext's own document permissions still apply on top."""
    return allowed(OPEN_REGISTER, user)


def can_see_sales_by_person(user=None):
    """The sales by salesperson report, with each person's commission. Nobody
    but a manager until a shop names someone."""
    from esafepos.report_permissions import decision

    choice = decision("salespeople", user)
    return allowed(SALES_BY_PERSON, user) if choice is None else choice


def can_see_system_check(user=None):
    """The system check (versions, outlet setup, stuck shifts, recent errors).
    Nobody but a manager until a shop names someone."""
    return allowed(SYSTEM_CHECK, user)


def can_close_register(user=None):
    """Close a shift and count the drawer. ERPNext's own document permissions
    still apply on top."""
    return allowed(CLOSE_REGISTER, user)


def can_sell_on_account(user=None):
    """Put part or all of a sale on the customer's account (esafepos.credit_sales).
    Nobody but a manager until a shop names someone."""
    return allowed(SELL_ON_ACCOUNT, user)


def can_take_customer_payments(user=None):
    """Take a customer's payment of what they owe at the till."""
    return allowed(TAKE_PAYMENTS, user)


def can_set_customer_credit(user=None):
    """Allow a customer on account and set their credit limit from the till."""
    return allowed(SET_CREDIT, user)


def can_see_sales_reports(user=None):
    """The sales and cash summary in Insights. Nobody but a manager until a shop
    names someone."""
    from esafepos.report_permissions import decision

    choices = [decision(key, user) for key in ("summary", "products", "customers", "outlets")]
    return allowed(SALES_REPORTS, user) if all(choice is None for choice in choices) else any(choices)


def can_see_cashier_report(user=None):
    """How each cashier did, in Insights. Nobody but a manager until a shop
    names someone."""
    from esafepos.report_permissions import decision

    choice = decision("cashiers", user)
    return allowed(CASHIER_REPORT, user) if choice is None else choice


def can_see_profit(user=None):
    """What the goods cost and the profit on them, in Insights (the Profit tab,
    and the cost columns of Products). Nobody but a manager until a shop names
    someone."""
    from esafepos.report_permissions import decision

    choice = decision("profit", user)
    return allowed(PROFIT, user) if choice is None else choice
