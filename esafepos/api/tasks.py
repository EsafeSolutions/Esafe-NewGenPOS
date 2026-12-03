"""Outlet-scoped task management and live, permission-filtered B2B reminders.

Tasks are private to their creator/assignee and outlet managers. No direct
DocType grants: all mutations pass through these checks.
"""
import frappe
from frappe.utils import add_days, get_datetime, now_datetime, nowdate

from esafepos.api import permissions
from esafepos.features import enabled

TASK = "EsafePOS Task"
FIELDS = ["name", "title", "notes", "due_date", "remind_at", "status", "priority",
          "customer", "employee", "assigned_user", "owner", "modified"]


def context(pos_profile):
    if frappe.session.user == "Guest":
        frappe.throw("Sign in to manage tasks.", frappe.PermissionError)
    from esafepos import reports_access
    if reports_access.reports_only() or not frappe.has_permission("POS Invoice", "read"):
        frappe.throw("POS staff access is required to manage tasks.", frappe.PermissionError)
    permissions.assert_outlet(pos_profile)
    profile = frappe.get_cached_doc("POS Profile", pos_profile)
    profile.check_permission("read")
    return profile


def task_access(doc, profile):
    if doc.pos_profile != profile.name or not (
            permissions.is_manager() or doc.owner == frappe.session.user
            or doc.assigned_user == frappe.session.user):
        frappe.throw("You cannot access this task.", frappe.PermissionError)


@frappe.whitelist()
def search_links(pos_profile, kind, text=""):
    profile = context(pos_profile)
    if kind == "Customer":
        return frappe.get_list("Customer", filters={"disabled": 0},
                               or_filters={"name": ["like", "%" + text[:80] + "%"],
                                           "customer_name": ["like", "%" + text[:80] + "%"]},
                               fields=["name", "customer_name as label"], limit_page_length=30)
    if kind == "Employee" and frappe.db.exists("DocType", "Employee"):
        # Native Employee read access is required to delegate work.
        return frappe.get_list("Employee", filters={"company": profile.company, "status": "Active"},
                               or_filters={"name": ["like", "%" + text[:80] + "%"],
                                           "employee_name": ["like", "%" + text[:80] + "%"]},
                               fields=["name", "employee_name as label"], limit_page_length=30)
    return []


@frappe.whitelist()
def save_task(pos_profile, payload):
    profile = context(pos_profile)
    values = frappe.parse_json(payload)
    if not isinstance(values, dict):
        frappe.throw("Invalid task data.")
    if values.get("name"):
        frappe.db.sql("select name from `tabEsafePOS Task` where name = %s for update", (values["name"],))
        doc = frappe.get_doc(TASK, values["name"])
        task_access(doc, profile)
        if str(doc.modified) != values.get("modified"):
            frappe.throw("This task changed. Refresh before saving.")
    else:
        doc = frappe.new_doc(TASK)
        doc.pos_profile = profile.name
    # Assignees may update progress; reassignment and task content belong to
    # the creator/manager so a recipient cannot redirect another user's work.
    editor = doc.is_new() or doc.owner == frappe.session.user or permissions.is_manager()
    if editor:
        title = str(values.get("title") or "").strip()
        if not title or len(title) > 140:
            frappe.throw("Enter a task title of up to 140 characters.")
        doc.title = title
        doc.notes = str(values.get("notes") or "")[:4000]
        doc.priority = values.get("priority", "Normal")
        if doc.priority not in ("Low", "Normal", "High", "Urgent"):
            frappe.throw("Invalid priority.")
        if not values.get("due_date") or not values.get("remind_at"):
            frappe.throw("Choose a due date and reminder time (site time).")
        doc.due_date = get_datetime(values["due_date"]).date()
        doc.remind_at = get_datetime(values["remind_at"])
        if doc.remind_at.date() > doc.due_date:
            frappe.throw("The reminder must be on or before the due date.")
        customer = values.get("customer") or None
        if customer:
            customer_doc = frappe.get_doc("Customer", customer)
            customer_doc.check_permission("read")
            if customer_doc.disabled:
                frappe.throw("Choose an enabled customer.")
        doc.customer = customer
        employee = values.get("employee") or None
        assigned_user = None
        if employee:
            emp = frappe.get_doc("Employee", employee)
            # Preserving an existing assignment does not require the assignee
            # to possess access to other employees' HR records.
            if doc.is_new() or employee != doc.employee:
                emp.check_permission("read")
            if emp.company != profile.company or emp.status != "Active":
                frappe.throw("Choose an active employee in this company.")
            assigned_user = emp.user_id or None
            if assigned_user and (not frappe.get_cached_value("User", assigned_user, "enabled")
                                  or not permissions.can_use_outlet(pos_profile, assigned_user)):
                frappe.throw("The employee's user must be enabled and assigned to this outlet.")
        doc.employee, doc.assigned_user = employee, assigned_user
    doc.status = values.get("status", "Open")
    if doc.status not in ("Open", "In progress", "Completed", "Cancelled"):
        frappe.throw("Invalid task status.")
    doc.save(ignore_permissions=True)
    return {field: str(doc.get(field)) if field in ("modified", "remind_at", "due_date")
            else doc.get(field) for field in FIELDS}


def automatic_reminders(profile):
    """Derived on read: clearing/paying a source removes its reminder immediately."""
    rows = []
    if not enabled("enable_regular_invoices"):
        return rows
    horizon = add_days(nowdate(), 7)
    if enabled("enable_cheque_tracking") and permissions.can_take_customer_payments() and frappe.has_permission("EsafePOS Customer Cheque", "read"):
        cheques = frappe.get_list("EsafePOS Customer Cheque", filters={
            "pos_profile": profile.name, "company": profile.company,
            "status": ["in", ["Received", "Deposited", "Bounced", "Returned"]],
            "cheque_date": ["<=", horizon]},
            fields=["name", "customer", "reference_no", "cheque_date", "status", "amount", "currency"],
            order_by="cheque_date asc", limit_page_length=501)
        for row in cheques:
            if not frappe.has_permission("Customer", "read", doc=row.customer):
                continue
            action = {"Received": "Deposit cheque", "Deposited": "Follow up cheque clearance",
                      "Bounced": "Follow up bounced cheque", "Returned": "Follow up returned cheque"}[row.status]
            rows.append(dict(id="cheque:" + row.name, title=action + " " + row.reference_no,
                             customer=row.customer, due_date=str(row.cheque_date),
                             remind_at=str(add_days(row.cheque_date, -1)) + " 09:00:00",
                             source="Cheque", source_name=row.name, source_status=row.status,
                             amount=row.amount, currency=row.currency))
    if frappe.has_permission("Sales Invoice", "read"):
        invoices = frappe.get_list("Sales Invoice", filters={"company": profile.company,
            "esafepos_b2b_profile": profile.name, "docstatus": 1, "is_return": 0,
            "is_pos": 0, "outstanding_amount": [">", 0], "due_date": ["<=", horizon]},
            fields=["name", "customer", "due_date", "outstanding_amount", "currency"],
            order_by="due_date asc", limit_page_length=501)
        for row in invoices:
            if not frappe.has_permission("Customer", "read", doc=row.customer):
                continue
            rows.append(dict(id="invoice:" + row.name, title="Collect invoice " + row.name,
                             customer=row.customer, due_date=str(row.due_date),
                             remind_at=str(row.due_date) + " 09:00:00", source="Invoice",
                             source_name=row.name, amount=row.outstanding_amount, currency=row.currency))
    return rows


@frappe.whitelist()
def list_tasks(pos_profile):
    profile = context(pos_profile)
    if not frappe.db.exists("DocType", TASK):
        frappe.throw("Run site migration to install Tasks & reminders.")
    filters = {"pos_profile": profile.name}
    options = {} if permissions.is_manager() else {"or_filters": {
        "owner": frappe.session.user, "assigned_user": frappe.session.user}}
    # Explicit scope above replaces DocType grants. Never expose tasks through
    # generic list/read APIs; the DocType has no user permission grants.
    tasks = frappe.get_all(TASK, filters=dict(filters, status=["in", ["Open", "In progress"]]), fields=FIELDS, order_by="due_date asc",
                           limit_page_length=501, **options)
    closed = frappe.get_all(TASK, filters=dict(filters, status=["in", ["Completed", "Cancelled"]]),
                            fields=FIELDS, order_by="modified desc", limit_page_length=101, **options)
    reminders = automatic_reminders(profile)
    return {"tasks": tasks[:500] + closed[:100], "automatic": reminders[:500],
            "truncated": len(tasks) > 500 or len(closed) > 100 or len(reminders) > 500,
            "server_now": str(now_datetime()), "today": nowdate(),
            "timezone": frappe.get_system_settings("time_zone"),
            "can_manage": permissions.is_manager(), "user": frappe.session.user}
